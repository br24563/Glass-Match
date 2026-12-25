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
from glassmatch import crossref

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


# The pairs limits and weights were first compared on (PR 10), split by the
# stating glass. A group holding one of their tuning glasses stays in tuning.
FIRST_SOURCES = {"HIKARI-XLSX-2025-06-01", "CDGM-CAT", "HOYA-CAT", "OHARA-CAT"}


def groups(pairs: pd.DataFrame) -> pd.Series:
    """For each pair, a name for the glasses connected to it through any
    pairs: the first id among them."""
    parent = {}

    def root(g):
        parent.setdefault(g, g)
        while parent[g] != g:
            parent[g] = parent[parent[g]]
            g = parent[g]
        return g
    a, b = (pairs[c].astype(str) for c in ("glass_id_a", "glass_id_b"))
    for x, y in zip(a, b):
        lo, hi = sorted((root(x), root(y)))
        parent[hi] = lo
    return a.map(root)


def parts(pairs: pd.DataFrame) -> pd.Series:
    """TUNING or HELD_BACK for each pair, the same for all connected glasses,
    so that no glass, and no pair stated twice, is in both. Decided by the
    first-used stating glasses in the group, else by the group's first id."""
    group = groups(pairs)
    first = pairs["source_id"].isin(FIRST_SOURCES)
    seen = pairs["glass_id_a"][first].astype(str).groupby(group[first]).agg(
        lambda ids: TUNING if any(part(g) == TUNING for g in ids) else HELD_BACK)
    return group.map(lambda g: seen[g] if g in seen.index else part(g))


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
    which = pairs["part"] if "part" in pairs.columns else parts(pairs)
    wanted = {}                         # original -> [(pair number, partner)]
    rows = []
    for number, a, b, source, relation, half in zip(
            pairs.index, pairs["glass_id_a"].astype(str),
            pairs["glass_id_b"].astype(str), pairs["source_id"],
            pairs["relation"], which):
        for direction, orig, partner in ((FORWARD, a, b), (REVERSE, b, a)):
            wanted.setdefault(orig, []).append((len(rows), partner))
            rows.append({
                "pair": number, "original": orig, "partner": partner,
                "direction": direction, "part": half,
                "states": ("near-equivalent, reviewed"
                           if crossref.kind(relation) == crossref.REVIEWED
                           else crossref.describe(relation, source)),
                "stated_by": makers.get(a, ""),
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


def distinct(rows: pd.DataFrame) -> pd.DataFrame:
    """Each search and partner once, however many makers state the pair."""
    return rows.drop_duplicates(["original", "partner"])


def ceiling(rows: pd.DataFrame) -> int:
    """Pairs that can be first among their maker's glasses at most: when one
    glass has two stated equivalents from a maker, only one can be first."""
    return len(rows.drop_duplicates(["original", "partner_maker"]))


def chunks(pairs: pd.DataFrame, n: int) -> list:
    """`pairs` in at most n parts of like size, connected glasses together so
    that each is searched in one part only. evaluate() over them, joined and
    sorted by `pair`, is evaluate() over all."""
    group = groups(pairs)
    size = group.value_counts()
    n = min(n, len(size))
    load, where = [0] * n, {}
    for g, k in size.items():           # the largest group first
        i = load.index(min(load))
        load[i] += k
        where[g] = i
    at = group.map(where)
    return [pairs[at == i] for i in range(n)]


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


def wide_search(db, glass_id: str) -> alt.Alternatives:
    """A search wide enough to score again with every setting, also for an
    infrared material, whose own limits are wider than WIDE."""
    wide = alt.find_alternatives(db, glass_id, limits=WIDE)
    own = alt.default_limits(wide.triad, _finite(wide.original.get("v")))
    need = {p: max(WIDE[p], own[p]) for p in alt.GATE if own[p] == own[p]}
    if all(need[p] <= WIDE[p] for p in need):
        return wide
    return alt.find_alternatives(db, glass_id, limits=need)


def try_settings(db, pairs: pd.DataFrame, settings: dict) -> dict:
    """{name: rows of evaluate()} for {name: {"limits": .., "weights": ..}},
    counting only what is inside the limits."""
    known = set(db.summary_frame()["glass_id"])
    ids = {*pairs["glass_id_a"].astype(str), *pairs["glass_id_b"].astype(str)}
    wide = {g: wide_search(db, g) for g in sorted(ids & known)}
    return {name: evaluate(db, pairs, search=lambda g, s=s: rescore(
                wide[g], s.get("limits", {}), s.get("weights", {})))
            for name, s in settings.items()}


def setting_row(name: str, rows: pd.DataFrame) -> dict:
    """figures() of one setting over the pairs that can be found, with the
    length of the lists: a wider limit finds more pairs by listing more of
    everything."""
    can = distinct(rows[rows["findable"]])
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


def compare(found: dict, base: str, other: str) -> pd.DataFrame:
    """What `other` costs and saves against `base` (names in try_settings'
    result), per part and per statement: findable pairs no longer inside the
    limits, partners first among their maker's, and the mean list."""
    before, after = found[base], found[other]
    out = []
    for (half, states), b in before[before["findable"]].groupby(["part", "states"]):
        a = after.loc[b.index]
        out.append({
            "part": half, "states": states, "pairs": len(b),
            "lost": int((b["within_limits"] & ~a["within_limits"]).sum()),
            "top1_before": int((b["rank_in_maker"] == 1).sum()),
            "top1_after": int((a["rank_in_maker"] == 1).sum()),
            **{f"list_{k}": round(float(
                r.drop_duplicates("original")["n_inside"].mean()), 1)
               for k, r in (("before", b), ("after", a))}})
    return pd.DataFrame(out)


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


def _by_statement(rows: pd.DataFrame) -> list:
    """[(statement and direction, rows)], the larger sources first."""
    order = rows["states"].value_counts().index
    return [(f"{x}, {d}", rows[(rows["states"] == x) & (rows["direction"] == d)])
            for x in order for d in (FORWARD, REVERSE)]


def markdown(rows: pd.DataFrame) -> str:
    """The figures of docs/VALIDATION.md, from evaluate()'s rows."""
    can = rows[rows["findable"]]
    once = distinct(can)
    n = len(distinct(rows)) // 2
    out = [f"{len(rows) // 2} statements about {n} different pair"
           f"{'' if n == 1 else 's'}, each searched both ways with the default "
           "settings. All tables but the causes count the pairs that can be "
           "found; the total counts a pair once however many makers state it.", "",
           "**Rank among the listed glasses of the partner's own maker**", "",
           *_table([*_by_statement(can), ("total, both ways", once)], "rank_in_maker"),
           f"At most {_share(ceiling(once), len(once))} of the total could be "
           "first here: where one glass has several stated partners from a "
           "maker, only one can be. Of the "
           f"{int((once['rank_in_maker'] > 1).sum())} listed that are not first, "
           f"{int(once['variants_only'].sum())} are behind only glasses of the "
           "same six-digit code as the partner (variants of one glass, such as "
           "H-K9L and H-K9LGT).", "",
           "**Rank among all alternatives listed**", "",
           *_table([*_by_statement(can), ("total, both ways", once)], "rank"),
           "**Not inside the limits** (n and V distances in multiples of the "
           "limit)", ""]
    for states in rows["states"].value_counts().index:
        r = rows[rows["states"] == states]
        if (r["cause"] != "").any():
            out += [f"{states}, {len(r) // 2} pairs:", "", *_causes(r)]
    out += ["**The two parts** (rank among the partner's maker)", "",
            *_table([(f"{p}, {x}", can[(can["part"] == p) & (can["states"] == x)])
                     for p in (TUNING, HELD_BACK)
                     for x in can["states"].value_counts().index], "rank_in_maker")]
    return "\n".join(out)


def compare_markdown(table: pd.DataFrame) -> str:
    out = ["| Part | Stated by | Searches | No longer inside | First in maker, "
           "before | after | Mean list, before | after |", "|---" * 8 + "|"]
    for r in table.to_dict("records"):
        out.append(f"| {r['part']} | {r['states']} | {r['pairs']} | "
                   f"{_share(r['lost'], r['pairs'])} | "
                   f"{_share(r['top1_before'], r['pairs'])} | "
                   f"{_share(r['top1_after'], r['pairs'])} | "
                   f"{r['list_before']:g} | {r['list_after']:g} |")
    return "\n".join([*out, ""])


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
