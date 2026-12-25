"""Cross-manufacturer equivalency candidates (computational, never auto-merged).

A glass substitution question - "is there an S-BSL7 that does what my N-BK7
does?" - is a real optical-engineering task, but answering it wrongly is
expensive: a wrong substitution invalidates a design.

So this module deliberately draws a hard line:

* It produces **candidates**: pairs of glasses that are numerically close on the
  properties GlassMatch actually has, scored transparently.
* It never **merges** anything. Nothing here writes to the database, nothing
  here asserts that two glasses are interchangeable.
* Every row carries its deltas, the properties actually compared, and a
  ``verification`` string, so a reviewer can check it against melt data and
  manufacturer cross-reference charts.

Curated, human-reviewed pairs in ``data/normalized/equivalents.csv`` are
surfaced alongside and tagged ``curated``, so a computed guess can never
masquerade as a reviewed equivalence.

To replace one particular material - obsolete, crystal or IR included - use
``glassmatch.alternatives``; this module compares the current glasses of the
whole catalog with each other.

Default tolerances (n_d +/-0.01, V_d +/-3) describe the range within which a
designer would say "worth checking", not the range within which they would say
"equivalent".
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from glassmatch import crossref

# Properties compared, as (tolerance, weight). Tolerance is the deviation at
# which a property stops contributing to the confidence score; weight is its
# importance relative to the others.
COMPARED_PROPERTIES: dict[str, tuple[float, float]] = {
    "nd": (0.01, 3.0),        # refractive index at 587.6 nm
    "vd": (3.0, 2.0),         # Abbe number
    "density": (0.15, 1.0),   # g/cm3
    "cte": (0.6, 1.0),        # 1e-6 / K
    "tg": (25.0, 0.5),        # degC
}

# nd/vd gate: a pair must be inside these to be considered at all, whatever the
# other properties say. These drive the spatial index, so they are kept in sync
# with COMPARED_PROPERTIES.
GATE_PROPERTIES = ("nd", "vd")

UNVERIFIED = "unverified - computational candidate; check melt data before substitution"

PAIR_COLUMNS = ["glass_id_a", "glass_a", "manufacturer_a", "glass_id_b", "glass_b",
                "manufacturer_b", "confidence", "relation_suggestion", "shared_props",
                "d_nd", "d_vd", "d_density", "d_cte", "nd_a", "nd_b", "vd_a", "vd_b",
                "material_class", "status", "verification", "source_id"]


@dataclass(frozen=True)
class EquivalencyCriteria:
    """User-facing knobs for what counts as a candidate worth reviewing."""

    max_dnd: float = 0.01
    max_dvd: float = 3.0
    max_ddensity: float = 0.15
    max_dcte: float = 0.6
    min_shared_props: int = 2
    require_cross_manufacturer: bool = True
    require_same_material_class: bool = True
    exclude_status: tuple = ("obsolete",)
    min_confidence: float = 0.60
    max_per_glass: int = 5
    tolerance_overrides: dict = field(default_factory=dict)

    def tolerance(self, prop: str) -> float:
        """Effective tolerance for ``prop``: an override (the UI sliders), else
        this object's own limit, else the module default."""
        if prop in self.tolerance_overrides:
            return float(self.tolerance_overrides[prop])
        own = {"nd": self.max_dnd, "vd": self.max_dvd,
               "density": self.max_ddensity, "cte": self.max_dcte}
        return float(own.get(prop, COMPARED_PROPERTIES.get(prop, (0.0, 0.0))[0]))

    def as_dict(self) -> dict:
        return {
            "max_dnd": self.tolerance("nd"), "max_dvd": self.tolerance("vd"),
            "max_ddensity": self.tolerance("density"),
            "max_dcte": self.tolerance("cte"),
            "min_shared_props": self.min_shared_props,
            "require_cross_manufacturer": self.require_cross_manufacturer,
            "require_same_material_class": self.require_same_material_class,
        }


def _relation_label(conf: float, shared: int) -> str:
    if conf >= 0.97 and shared >= 3:
        return "very close - likely equivalent class"
    if conf >= 0.88:
        return "close - worth checking"
    return "possible - review before use"


def _numbers(frame: pd.DataFrame, col: str) -> np.ndarray:
    """A column as floats; missing, non-numeric and infinite become NaN."""
    if col not in frame.columns:
        return np.full(len(frame), np.nan)
    v = pd.to_numeric(frame[col], errors="coerce").to_numpy(dtype=float,
                                                            na_value=np.nan)
    return np.where(np.isfinite(v), v, np.nan)


def _eligible(summary: pd.DataFrame, criteria: EquivalencyCriteria) -> pd.DataFrame:
    """Rows eligible to take part: not excluded by status, nd and vd present."""
    if summary is None or summary.empty or "nd" not in summary.columns:
        return pd.DataFrame()
    view = summary
    if criteria.exclude_status and "status" in view.columns:
        view = view[~view["status"].isin(criteria.exclude_status)]
    for prop in GATE_PROPERTIES:
        view = view[np.isfinite(_numbers(view, prop))]
    return view


def _cap_per_glass(df: pd.DataFrame, max_per_glass: int) -> pd.DataFrame:
    """Limit each glass to its ``max_per_glass`` best partners, rank-based.

    Counting slots while walking a globally sorted list is order-dependent: a
    popular glass (N-BK7 has dozens of near-identical counterparts) consumes
    every slot before quieter glasses are reached, and can end up with none at
    all. Ranking each glass's own partners instead (best first, ties by
    glass_id) makes the cap independent of iteration order, and a pair stays
    when either side ranks it - so every glass keeps its best partner.
    """
    if df.empty or not max_per_glass or max_per_glass <= 0:
        return df
    n = len(df)
    sides = pd.DataFrame({
        "glass": np.concatenate([df["glass_id_a"], df["glass_id_b"]]),
        "partner": np.concatenate([df["glass_id_b"], df["glass_id_a"]]),
        "confidence": np.tile(df["confidence"].to_numpy(), 2)})
    sides = sides.sort_values(["glass", "confidence", "partner"],
                              ascending=[True, False, True])
    ranked = (sides.groupby("glass").cumcount() < max_per_glass).sort_index().to_numpy()
    return df[ranked[:n] | ranked[n:]]


def candidate_pairs(summary: pd.DataFrame,
                    criteria: EquivalencyCriteria | None = None) -> pd.DataFrame:
    """All cross-maker candidate pairs in ``summary``, best first.

    ``summary`` is :meth:`GlassDatabase.summary_frame`. Each unordered pair
    appears once with the smaller glass_id as side "a" and every delta as
    (b - a), ordered by confidence, then capped per glass.

    Confidence is the weighted closeness over the properties both glasses
    have. A property missing on either side is skipped and does not penalize -
    but skipping too many is what ``min_shared_props`` guards.
    """
    crit = criteria or EquivalencyCriteria()
    empty = pd.DataFrame(columns=PAIR_COLUMNS)
    view = _eligible(summary, crit)
    if len(view) < 2:
        return empty
    from scipy.spatial import cKDTree
    values = {p: _numbers(view, p) for p in COMPARED_PROPERTIES}
    # A k-d tree on gate-scaled coordinates keeps the search local as the
    # catalog grows; p=inf makes the gate the box the tolerances describe.
    # The exact limit is applied to the differences below.
    scaled = np.column_stack([values[p] / max(crit.tolerance(p), 1e-12)
                              for p in GATE_PROPERTIES])
    pairs = cKDTree(scaled).query_pairs(1.0 + 1e-6, p=np.inf, output_type="ndarray")
    ids = view["glass_id"].astype(str).to_numpy(dtype=object)

    def text(col, default=""):
        return (view[col].to_numpy(dtype=object) if col in view.columns
                else np.full(len(view), default, dtype=object))
    makers, classes = text("manufacturer_id"), text("material_class")
    i, j = pairs[:, 0], pairs[:, 1]
    # Orient each pair before anything is computed from it, so no value or
    # sign ever has to be swapped afterwards.
    flip = np.array(ids[i] > ids[j], dtype=bool)
    i, j = np.where(flip, j, i), np.where(flip, i, j)
    ok = np.ones(len(i), dtype=bool)
    if crit.require_cross_manufacturer:
        ok &= np.array(makers[i] != makers[j], dtype=bool)
    if crit.require_same_material_class:
        ok &= np.array(classes[i] == classes[j], dtype=bool)
    i, j = i[ok], j[ok]

    deltas = {p: v[j] - v[i] for p, v in values.items()}
    total, score, worst = (np.zeros(len(i)) for _ in range(3))
    shared = np.zeros(len(i), dtype=int)
    for prop, (_tol, weight) in COMPARED_PROPERTIES.items():
        tol = crit.tolerance(prop)
        if tol <= 0:
            continue
        dev = np.abs(deltas[prop]) / tol
        has = np.isfinite(dev)
        dev = np.where(has, dev, 0.0)
        worst = np.maximum(worst, dev)
        score += np.where(has, weight * np.maximum(0.0, 1.0 - dev), 0.0)
        total += np.where(has, weight, 0.0)
        shared += has
    conf = score / np.where(total > 0, total, 1.0)
    ok = ((total > 0) & (shared >= crit.min_shared_props) & (worst <= 1.0)
          & (conf >= crit.min_confidence))
    for prop in GATE_PROPERTIES:
        ok &= np.abs(deltas[prop]) <= crit.tolerance(prop)
    if not ok.any():
        return empty
    i, j, conf, shared = i[ok], j[ok], conf[ok], shared[ok]
    names, companies = text("glass"), text("manufacturer")
    df = pd.DataFrame({
        "glass_id_a": ids[i], "glass_a": names[i], "manufacturer_a": companies[i],
        "glass_id_b": ids[j], "glass_b": names[j], "manufacturer_b": companies[j],
        "confidence": conf.round(4),
        "relation_suggestion": [_relation_label(c, n) for c, n in zip(conf, shared)],
        "shared_props": shared,
        **{f"d_{p}": deltas[p][ok].round(6 if p == "nd" else 4)
           for p in ("nd", "vd", "density", "cte")},
        "nd_a": values["nd"][i], "nd_b": values["nd"][j],
        "vd_a": values["vd"][i], "vd_b": values["vd"][j],
        "material_class": classes[i], "status": "candidate",
        "verification": UNVERIFIED, "source_id": ""})
    df = df.sort_values(["confidence", "shared_props", "glass_id_a", "glass_id_b"],
                        ascending=[False, False, True, True])
    df = df.drop_duplicates(["glass_id_a", "glass_id_b"]).reset_index(drop=True)
    return _cap_per_glass(df, crit.max_per_glass)[PAIR_COLUMNS].reset_index(drop=True)


def candidates_for(summary: pd.DataFrame, glass_id: str,
                   criteria: EquivalencyCriteria | None = None,
                   max_results: int = 5) -> pd.DataFrame:
    """Candidate substitutions for one glass, from that glass's point of view
    (deltas keep their sign: candidate minus the glass of interest)."""
    crit = criteria or EquivalencyCriteria()
    view = _eligible(summary, crit)
    if view.empty or not (view["glass_id"] == glass_id).any():
        return pd.DataFrame()
    # The answer depends only on this glass's partners and, through the
    # per-glass cap, on theirs: everything within twice the gate.
    near = np.ones(len(view), dtype=bool)
    at = int(np.argmax((view["glass_id"] == glass_id).to_numpy()))
    for prop in GATE_PROPERTIES:
        v = _numbers(view, prop)
        near &= np.abs(v - v[at]) <= 2.0 * crit.tolerance(prop) * (1 + 1e-6)
    pairs = candidate_pairs(view[near], crit)
    first = pairs["glass_id_a"] == glass_id
    hit = pairs[first | (pairs["glass_id_b"] == glass_id)]
    if hit.empty:
        return pd.DataFrame()
    first = first[hit.index]
    out = pd.DataFrame({
        "glass_id": hit["glass_id_b"].where(first, hit["glass_id_a"]),
        "glass": hit["glass_b"].where(first, hit["glass_a"]),
        "manufacturer": hit["manufacturer_b"].where(first, hit["manufacturer_a"]),
        **{c: hit[c] for c in ("confidence", "relation_suggestion", "shared_props")},
        **{c: hit[c].where(first, -hit[c])
           for c in ("d_nd", "d_vd", "d_density", "d_cte")},
        "status": "candidate", "verification": UNVERIFIED})
    return out.head(max_results).reset_index(drop=True)


def curated_equivalents(equivalents: pd.DataFrame, glass_id: str) -> pd.DataFrame:
    """Pairs a maker lists (or a maintainer reviewed) for one glass, tagged so
    they outrank candidates. `verification` says what the source states: a
    match of glass codes is not a statement that two glasses are similar."""
    if equivalents is None or equivalents.empty:
        return pd.DataFrame()
    hit = equivalents[(equivalents["glass_id_a"] == glass_id) |
                      (equivalents["glass_id_b"] == glass_id)].copy()
    if hit.empty:
        return hit
    hit["status"] = "curated"
    hit["verification"] = ["curated - " + crossref.describe(r, s) for r, s in
                           zip(hit["relation"], hit["source_id"])]
    return hit


def equivalence_report(summary: pd.DataFrame, equivalents: pd.DataFrame | None = None,
                       criteria: EquivalencyCriteria | None = None) -> dict:
    """Candidate table plus the counts the UI shows above it."""
    pairs = candidate_pairs(summary, criteria)
    curated = 0 if equivalents is None else crossref.distinct_pairs(equivalents)
    return {
        "pairs": pairs,
        "n_candidate_pairs": len(pairs),
        "n_curated_pairs": curated,
        "n_glasses_with_candidates": len(set(pairs["glass_id_a"]) | set(pairs["glass_id_b"])),
        "criteria": (criteria or EquivalencyCriteria()).as_dict(),
    }
