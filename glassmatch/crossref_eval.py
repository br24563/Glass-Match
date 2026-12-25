"""How well Find Alternatives recovers the equivalents glass makers state.

data/normalized/equivalents.csv holds pairs a maker lists as similar. Each is
searched both ways with glassmatch.alternatives.find_alternatives: from the
glass whose maker states it (FORWARD, glass_id_a) and from the glass it names
(REVERSE). `evaluate` gives one row per search and pair: whether the stated
equivalent was listed, its rank, and - when it is not inside the limits - why,
by the first rule in `_cause` that holds.

A maker's "similar glass" is its own opinion, not proof of the nearest glass,
so these are figures to compare settings with, not an accuracy.

Pure functions; scripts/evaluate_cross_references.py runs them over the
database and writes the committed report.
"""
from __future__ import annotations

import hashlib
from dataclasses import replace

import numpy as np
import pandas as pd

from glassmatch import alternatives as alt

FORWARD, REVERSE = "as stated", "reverse"
TUNING, HELD_BACK = "tuning", "held back"
TUNING_SHARE = 0.7
TOPS = (1, 3, 5, 10)

# Causes that no limit or weight can change: with default settings these
# partners are never offered, or cannot be compared.
NOT_IN_DB, NO_INDEX = "not in the database", "no index data"
OBSOLETE, MIRROR = "obsolete", "mirror-only"
BY_DESIGN = (NOT_IN_DB, NO_INDEX, OBSOLETE, MIRROR)
OUT_N, OUT_V = "outside the index limit", "outside the V limit"
OUT_BOTH, OTHER = "outside both limits", "dropped by something else"
CAUSES = (*BY_DESIGN, OUT_N, OUT_V, OUT_BOTH, OTHER)
_EDGE = 1 + 1e-9                        # as find_alternatives draws the limit


def part(glass_id: str) -> str:
    """TUNING or HELD_BACK, from a hash of the id: the same on every machine
    and whatever other pairs are added."""
    h = int(hashlib.sha256(str(glass_id).encode("utf-8")).hexdigest()[:8], 16)
    return TUNING if h / 2 ** 32 < TUNING_SHARE else HELD_BACK


def _cause(partner, summary, index, n_over, v_over) -> str:
    """Why `partner` is not inside the limits of a search that ran."""
    if partner not in summary.index:
        return NOT_IN_DB
    if not np.isfinite([n_over, v_over]).all():
        return NO_INDEX
    if summary.at[partner, "status"] == "obsolete":
        return OBSOLETE
    if summary.at[partner, "data_tier"] == "unverified_mirror":
        return MIRROR
    if n_over > _EDGE and v_over > _EDGE:
        return OUT_BOTH
    if n_over > _EDGE:
        return OUT_N
    return OUT_V if v_over > _EDGE else OTHER


def _code(index, glass_id) -> tuple:
    """n and V as in the six-digit glass code (517642)."""
    return (round(float(index.at[glass_id, "n"]), 3),
            round(float(index.at[glass_id, "v"]), 1))


def evaluate(db, pairs: pd.DataFrame | None = None, *, limits: dict | None = None,
             search=None) -> pd.DataFrame:
    """One row per pair and direction. `pairs` defaults to every stated pair;
    `limits` replace those defaults. `search` (glass_id -> Alternatives)
    stands in for find_alternatives (try_settings)."""
    search = search or (lambda g: alt.find_alternatives(db, g, limits=limits))
    pairs = db.equivalents if pairs is None else pairs
    summary = db.summary_frame().set_index("glass_id", drop=False)
    makers = summary["manufacturer_id"].to_dict()
    wanted = {}                         # original -> [(pair number, partner)]
    rows = []
    for a, b, source in zip(pairs["glass_id_a"].astype(str),
                            pairs["glass_id_b"].astype(str), pairs["source_id"]):
        for direction, orig, partner in ((FORWARD, a, b), (REVERSE, b, a)):
            wanted.setdefault(orig, []).append((len(rows), partner))
            rows.append({
                "original": orig, "partner": partner, "direction": direction,
                "part": part(a), "stated_by": makers.get(a, ""),
                "other_maker": makers.get(b, ""),
                "partner_maker": makers.get(partner, ""), "source_id": source,
                "listed": False, "within_limits": False, "rank": np.nan,
                "rank_in_maker": np.nan, "n_listed": 0, "n_inside": 0,
                "variants_only": False,
                "d_n": np.nan, "d_v": np.nan, "n_over": np.nan,
                "v_over": np.nan, "cause": NOT_IN_DB})
    tables = {}                         # band -> index table
    for orig, partners in wanted.items():
        if orig not in summary.index:
            continue
        found = search(orig)
        if found.triad not in tables:
            tables[found.triad] = alt._index_table(db, summary, found.triad)
        index, t = tables[found.triad], found.table
        ids = t["glass_id"].tolist()
        at = {g: i for i, g in enumerate(ids)}
        for k, partner in partners:
            r = rows[k]
            r["n_listed"] = len(t)
            r["n_inside"] = int(t["within_limits"].sum())
            if partner in index.index:
                for p in ("n", "v"):
                    d = float(index.at[partner, p]) - float(index.at[orig, p])
                    r[f"d_{p}"] = d
                    r[f"{p}_over"] = abs(d) / found.limits[p]
            if partner in at:
                i = at[partner]
                ahead = [g for g, m in zip(ids[:i], t["manufacturer_id"])
                         if m == r["partner_maker"]]
                r.update(listed=True, rank=i + 1, rank_in_maker=len(ahead) + 1,
                         within_limits=bool(t["within_limits"].iloc[i]),
                         variants_only=bool(ahead) and all(
                             _code(index, g) == _code(index, partner) for g in ahead))
            r["cause"] = ("" if r["within_limits"] else
                          _cause(partner, summary, index, r["n_over"], r["v_over"]))
    out = pd.DataFrame(rows)
    out["findable"] = ~out["cause"].isin(BY_DESIGN)
    return out


def figures(rows: pd.DataFrame, rank: str = "rank") -> dict:
    """Counts over `rows`. A missed pair ranks behind every listed one, so it
    is in the median, which is infinite when half or more are missed."""
    r = rows[rank].astype(float).fillna(np.inf)
    # The lower of the two middle values: the mean of 5 and "missed" is none.
    return {"pairs": len(rows), "listed": int(rows["listed"].sum()),
            "inside": int(rows["within_limits"].sum()),
            **{f"top{k}": int((r <= k).sum()) for k in TOPS},
            "median_rank": (float(np.sort(r.to_numpy())[(len(r) - 1) // 2])
                            if len(r) else float("nan"))}


def ceiling(rows: pd.DataFrame) -> int:
    """Pairs that can be first among their maker's glasses at most: when one
    glass has two stated equivalents from a maker, only one can be first."""
    return len(rows.drop_duplicates(["original", "partner_maker"]))


def chunks(pairs: pd.DataFrame, n: int) -> list:
    """`pairs` in at most n parts, in order: evaluate() over them, joined, is
    evaluate() over all."""
    cuts = np.linspace(0, len(pairs), min(n, len(pairs)) + 1).astype(int)
    return [pairs.iloc[i:j] for i, j in zip(cuts[:-1], cuts[1:])]


# Limits and weights to try, each a change from the defaults.
SETTINGS = {
    "default": {},
    **{f"index limit {x:g}": {"limits": {"n": x}} for x in (0.005, 0.015, 0.02)},
    **{f"V limit {x:g}": {"limits": {"v": x}} for x in (2.0, 4.0, 5.0)},
    "index weight 6": {"weights": {"n": 6.0}},
    "V weight 4": {"weights": {"v": 4.0}},
    "index and V weights doubled": {"weights": {"n": 6.0, "v": 4.0}},
    "partial dispersion weight 3": {"weights": {"p": 3.0}},
    **{f"without {alt.PROPERTIES[p][0]}": {"weights": {p: 0.0}}
       for p in ("p", "transmission", "density", "cte", "dn_dt", "tg")},
    "index and V only": {"weights": {
        p: 0.0 for p in alt.PROPERTIES if p not in alt.GATE}},
}


# Limits every setting fits inside.
WIDE = {p: max(alt.default_limits(None, 0.0)[p],
               *(s.get("limits", {}).get(p, 0.0) for s in SETTINGS.values()))
        for p in alt.GATE}


def rescore(wide: alt.Alternatives, limits: dict, weights: dict) -> alt.Alternatives:
    """What a search with these limits and weights (changes from the defaults)
    finds inside its limits, from one made with wider n and V limits. The
    comparisons take most of a search and do not depend on either, so many
    settings can be tried on one search. No top-up from outside the limits."""
    from glassmatch.matching import STATUS_RANK
    base = _finite(wide.original.get("v"))
    lim = {**alt.default_limits(wide.triad, base), **limits}
    w = {p: float(weights.get(p, alt.PROPERTIES[p][1])) for p in alt.PROPERTIES}
    t = wide.table
    d = {p: t[f"d_{p}"].to_numpy(dtype=float) for p in w}
    # Arrays, not frames: this runs once per search and setting.
    at = np.flatnonzero(np.logical_and.reduce(
        [np.abs(d[p]) / lim[p] <= _EDGE for p in alt.GATE]))
    ids, makers, status = (t[c].tolist() for c in
                           ("glass_id", "manufacturer_id", "status"))
    compared = t["n_compared"].tolist()
    found = []
    for i in at:
        both = [p for p in w if np.isfinite(d[p][i])]
        score = sum(w[p] * alt.closeness(p, d[p][i], lim[p]) for p in both)
        found.append((-round(100.0 * score / sum(w[p] for p in both), 1),
                      -compared[i], STATUS_RANK.get(status[i], len(STATUS_RANK)),
                      ids[i], makers[i]))
    found.sort()
    return replace(wide, limits=lim, table=pd.DataFrame({
        "glass_id": [f[3] for f in found], "manufacturer_id": [f[4] for f in found],
        "score": [-f[0] for f in found], "within_limits": True,
        "n_compared": [-f[1] for f in found]}))


def _finite(v) -> float:
    return float(v) if v is not None else float("nan")


def try_settings(db, pairs: pd.DataFrame, settings: dict) -> dict:
    """{name: rows of evaluate()} for {name: {"limits": .., "weights": ..}},
    counting only what is inside the limits."""
    known = set(db.summary_frame()["glass_id"])
    ids = {*pairs["glass_id_a"].astype(str), *pairs["glass_id_b"].astype(str)}
    wide = {g: alt.find_alternatives(db, g, limits=WIDE) for g in sorted(ids & known)}
    return {name: evaluate(db, pairs, search=lambda g, s=s: rescore(
                wide[g], s.get("limits", {}), s.get("weights", {})))
            for name, s in settings.items()}


def setting_row(name: str, rows: pd.DataFrame) -> dict:
    """figures() of one setting over the pairs that can be found, with the
    length of the lists: a wider limit finds more pairs by listing more of
    everything."""
    can = rows[rows["findable"]]
    maker = figures(can, "rank_in_maker")
    lists = rows.drop_duplicates("original")["n_inside"]
    return {"setting": name, **figures(can),
            **{f"top{k}_in_maker": maker[f"top{k}"] for k in TOPS},
            "list_median": float(lists.median()),
            "list_mean": round(float(lists.mean()), 1),
            "list_max": int(lists.max())}


def best_setting(table: pd.DataFrame) -> str:
    """The setting with most partners first among their maker's glasses, then
    in the top 3, then with the shorter lists; the earlier row in a tie."""
    order = table.sort_values(["top1_in_maker", "top3_in_maker", "list_mean"],
                              ascending=[False, False, True], kind="stable")
    return str(order["setting"].iloc[0])


# --- the report -------------------------------------------------------------

def _share(k: int, n: int) -> str:
    return f"{k} ({k / n:.1%})" if n else "-"


def _rank(v: float) -> str:
    return "missed" if v == np.inf else "-" if v != v else f"{v:g}"


def _table(groups, rank: str) -> list:
    """Markdown rows for [(label, rows)]."""
    out = ["| Searches | Pairs | Listed | Inside limits | "
           + " | ".join(f"Top {k}" for k in TOPS) + " | Median rank |",
           "|---" * (5 + len(TOPS)) + "|"]
    for label, rows in groups:
        f = figures(rows, rank)
        cells = [_share(f[c], f["pairs"])
                 for c in ("listed", "inside", *(f"top{k}" for k in TOPS))]
        out.append(f"| {label} | {f['pairs']} | " + " | ".join(cells)
                   + f" | {_rank(f['median_rank'])} |")
    return [*out, ""]


def _causes(rows: pd.DataFrame) -> list:
    out = ["| Why not inside the limits | As stated | Reverse | Listed anyway "
           "(top-up) | Median n | Largest n | Median V | Largest V |",
           "|---" * 8 + "|"]
    for cause in CAUSES:
        c = rows[rows["cause"] == cause]
        if c.empty:
            continue
        far = [f"{v:.2f}" if np.isfinite(v) else "-"
               for p in ("n_over", "v_over") for v in (c[p].median(), c[p].max())]
        by = c["direction"].value_counts()
        out.append(f"| {cause} | {by.get(FORWARD, 0)} | {by.get(REVERSE, 0)} | "
                   f"{int(c['listed'].sum())} | " + " | ".join(far) + " |")
    return [*out, ""]


def markdown(rows: pd.DataFrame) -> str:
    """The figures of docs/VALIDATION.md, from evaluate()'s rows."""
    ways = [(d, rows[rows["direction"] == d]) for d in (FORWARD, REVERSE)]
    can = [(d, r[r["findable"]]) for d, r in ways]
    scopes = ([(f"All, {d}", r) for d, r in ways]
              + [(f"Findable, {d}", r) for d, r in can])
    makers = sorted(set(rows["other_maker"]) - {""})
    out = [f"{len(rows) // 2} stated pairs, each searched both ways with the "
           "default settings.", "",
           "**Rank among all alternatives listed**", "", *_table(scopes, "rank"),
           "**Rank among the listed glasses of the partner's own maker**", "",
           *_table(scopes, "rank_in_maker"),
           "At most " + " and ".join(
               f"{_share(ceiling(r), len(r))} ({d})" for d, r in can)
           + " of the findable pairs could be first here: where one glass has "
           "several stated equivalents from a maker, only one can be. Of the "
           f"{int((rows['rank_in_maker'] > 1).sum())} listed pairs that are not "
           f"first, {int(rows['variants_only'].sum())} are behind only glasses "
           "of the same six-digit code as the partner (variants of one glass, "
           "such as H-K9L and H-K9LGT).", "",
           "**By maker of the named glass** (all pairs, rank among the "
           "partner's maker)", "",
           *_table([(f"{m}, {d}", r[r["other_maker"] == m])
                    for d, r in ways for m in makers], "rank_in_maker"),
           "**Pairs not inside the limits** (n and V distances in multiples "
           "of the limit)", "", *_causes(rows),
           "**The two parts** (findable pairs, rank among the partner's "
           "maker)", "",
           *_table([(f"{p}, {d}", r[r["part"] == p])
                    for p in (TUNING, HELD_BACK) for d, r in can],
                   "rank_in_maker")]
    return "\n".join(out)


def settings_markdown(table: pd.DataFrame) -> str:
    """Markdown for a table of setting_row()s."""
    out = ["| Setting | Pairs | Inside limits | Top 1 | Top 3 | Top 1 in maker "
           "| Top 3 in maker | List: median | mean | longest |",
           "|---" * 10 + "|"]
    for r in table.to_dict("records"):
        cells = [_share(r[c], r["pairs"]) for c in
                 ("inside", "top1", "top3", "top1_in_maker", "top3_in_maker")]
        out.append(f"| {r['setting']} | {r['pairs']} | " + " | ".join(cells)
                   + f" | {r['list_median']:g} | {r['list_mean']:g} | "
                   f"{r['list_max']} |")
    return "\n".join([*out, ""])
