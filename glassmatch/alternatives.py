"""Alternatives to one material: what could be used instead, and how it differs.

The question is asked most about materials one can no longer buy, so any
material can be the ORIGINAL - an obsolete glass, a crystal, a chalcogenide -
while only materials a designer can still get are offered as ALTERNATIVES.
(glassmatch.equivalency answers another question: which glasses in the whole
catalog are close to each other.)

* Index and dispersion decide what is listed. In the visible they are n_d and
  V_d (the catalog's; for a material with no catalog n_d, calculated from its
  measured index and labelled so). In any other band they are n and V of that
  band's wavelength triad (glassmatch.band), so IR materials are compared
  where they are used.
* Everything else is compared and shown, and never removes a material: a
  lead-free glass is 35 % lighter than the one it replaces, which a designer
  wants to see, not lose. `differs` names what is outside its limit.
* `score` (0-100) is the weighted closeness over the properties BOTH
  materials have a value for. A missing property is not scored; it is named
  in `not_compared`, and `n_compared` says how much the score rests on.
* Transmission is one-sided: only an alternative that passes less than the
  original loses score.
* With fewer than MIN_SHOWN inside the limits, the nearest outside them are
  added below, with `within_limits` False: IR materials are few and far apart
  in index, and "nothing is close to germanium" is worth less than what comes
  nearest.
* With NONE inside the limits, `suggestions` says which one limit, goal or
  source of data to change, to what value, and what that adds
  (glassmatch.relax).

* With goals ("like this, but lighter": glassmatch.goals) only materials that
  improve on every property asked for are listed, then those where one is
  unknown. The best trade-offs come first, each with what it gains and pays.

These are candidates to review, not equivalences: check the maker's datasheet
and melt data before substituting. Nothing here writes to the database.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property

import numpy as np
import pandas as pd

from glassmatch import band as gm_band
from glassmatch import crossref, durability, same_material, supply
from glassmatch import goals as gm_goals
from glassmatch import relax as gm_relax

# property -> (label, weight). The limits depend on the band (default_limits).
PROPERTIES: dict[str, tuple[str, float]] = {
    "n": ("index", 3.0),
    "v": ("dispersion V", 2.0),
    "p": ("partial dispersion", 1.5),
    "transmission": ("transmission", 1.5),
    "density": ("density", 1.0),
    "cte": ("CTE", 1.0),
    "dn_dt": ("dn/dT", 1.0),
    "tg": ("T_g", 0.5),
}
GATE = ("n", "v")

MIN_SHOWN = 5            # a shorter list is topped up from outside the limits
OUTSIDE_FACTOR = 3.0     # by at most this many times the limit (not in the IR)
IR_FROM_NM = 2500.0
VISIBLE = "Visible (F, d, C)"
# Bands an IR material or crystal is tried in when none is asked for.
AUTO_BANDS = ("MWIR", "LWIR", "SWIR", "NIR", "Visible")
IR_CLASSES = ("chalcogenide", "crystal", "crystal_ir")
DISAGREE_PCT = 10.0

COLUMNS = ["glass_id", "glass", "manufacturer", "manufacturer_id",
           "material_class", "status", "score", "within_limits", "n_compared",
           "n", "v", "p", "transmission", "density", "cte", "dn_dt", "tg",
           *(f"d_{p}" for p in PROPERTIES),
           "differs", "not_compared", "cross_reference", "supply",
           "relative_cost", "n_basis", "transmission_basis"]
GOAL_COLUMNS = ["goals", "best_trade_off", "gains", "trade_offs", "uv_edge"]


@dataclass
class Alternatives:
    """The answer for one material. `table` is empty when there is none, and
    `reason` then says why."""
    glass_id: str
    original: dict
    triad: tuple | None                 # None: visible, n_d and V_d
    limits: dict
    thickness_mm: float
    table: pd.DataFrame
    reason: str = ""
    hidden: dict = field(default_factory=dict)
    goals: dict = field(default_factory=dict)       # goal -> least improvement
    suggestions: list = field(default_factory=list)     # relax.Suggestion

    @property
    def band_label(self) -> str:
        return ("visible, n_d and V_d" if self.triad is None
                else gm_band.triad_label(self.triad))


def closeness(prop: str, delta: float, limit: float) -> float:
    """1 for no difference, falling linearly to 0 at the limit. For
    transmission only a loss counts."""
    if prop == "transmission" and delta >= 0:
        return 1.0
    return max(0.0, 1.0 - abs(delta) / limit) if limit > 0 else float(delta == 0)


def default_limits(triad, v_original: float) -> dict:
    """Difference at which a property stops counting as close. n and V are
    also the window an alternative must be inside.

    Visible: n_d 0.01 and V_d 3, as glassmatch.equivalency uses. Other bands
    have no customary V, so its window is relative. IR materials are few and
    far apart, and their properties larger (n 2.4-4, dn/dT to 400e-6/K), so
    past 2.5 um the limits are wider."""
    out = {"n": 0.01, "v": 3.0, "p": 0.01, "transmission": 2.0,
           "density": 0.15, "cte": 0.6, "dn_dt": 1.5, "tg": 25.0}
    if triad is not None:
        out["v"] = 0.05 * abs(v_original)
        if triad[1] >= IR_FROM_NM:
            out.update(n=0.05, v=0.25 * abs(v_original), p=0.02,
                       transmission=10.0, density=0.3, cte=2.0, dn_dt=15.0)
    return out


def combine_measurements(values: dict) -> tuple:
    """Transmission of one crystal from several published measurements
    {glass_id: pct | None} -> (value | None, basis). The lowest, naming the
    range; none when they disagree by more than DISAGREE_PCT points."""
    got = {g: float(v) for g, v in values.items() if v is not None}
    if not got:
        return None, "missing (no published measurement gives one)"
    lo, hi = min(got.values()), max(got.values())
    which = ", ".join(sorted(got))
    if hi - lo > DISAGREE_PCT:
        return None, (f"missing (published measurements of this material "
                      f"disagree: {lo:g}-{hi:g} %, {which})")
    span = f"{lo:g} %" if lo == hi else f"lowest of {lo:g}-{hi:g} %"
    return lo, (f"calculated from other published measurement(s) of this "
                f"material: {span}, {which}")


def _transmission(db, gid, lo_um, hi_um, thickness_mm, siblings) -> tuple:
    """Average internal transmittance over the band -> (pct | None, basis).
    A crystal page without k is answered by the material's other pages."""
    from glassmatch.transmission import band_transmission

    def one(g):
        groups = [{g: getattr(db, t).iloc[at]} if at is not None else {}
                  for t in ("transmission", "spectral_nk")
                  for at in (db._positions(t).get(g),)]
        return band_transmission(db, g, lo_um, hi_um, "Average",
                                 t_groups=groups[0], nk_groups=groups[1],
                                 thickness_mm=thickness_mm)
    v, basis = one(gid)
    if v is None and siblings:
        got, why = combine_measurements({g: one(g)[0] for g in siblings})
        if got is not None or "disagree" in why:
            return got, why
    return v, basis


def _isotropic_room_pages(db) -> pd.Series:
    """glass_id -> bool: False for a page of one ray of a birefringent
    crystal, or measured away from room temperature. Those describe a
    material as it is not in an ordinary lens."""
    g = db.glasses
    ok = gm_band.room_temperature_mask(g["glass_name"])
    if "optic_axis" in g.columns:
        ok = ok & ~g["optic_axis"].isin(["o", "e"]).to_numpy(dtype=bool)
    return pd.Series(ok, index=g["glass_id"].astype(str))


def _index_table(db, summary: pd.DataFrame, triad) -> pd.DataFrame:
    """glass_id-indexed n, v, p, n_basis for the band; NaN where not known."""
    bt = gm_band.band_table(db, triad or gm_band.PRESETS[VISIBLE])
    bt = bt.set_index("glass_id").reindex(summary.index)
    out = pd.DataFrame({"n": bt["n_mid"], "v": bt["v_band"], "p": bt["p_band"],
                        "n_basis": "calculated: " + bt["n_basis"].astype(object)})
    if triad is None:
        from glassmatch.derived import optical_figures
        nd, vd = (pd.to_numeric(summary[c], errors="coerce") for c in ("nd", "vd"))
        cat = nd.notna() & vd.notna()
        out["n"], out["v"] = nd.where(cat, out["n"]), vd.where(cat, out["v"])
        out["n_basis"] = out["n_basis"].mask(cat, "catalog n_d, V_d")
        # In the visible, partial dispersion means P_g,F, not the triad's P.
        fig = optical_figures(db)
        out["p"] = (fig["pgf"].reindex(summary.index) if "pgf" in fig.columns
                    else np.nan)
    return out


def bands_with_index(db, glass_id: str) -> list:
    """Names of the preset bands this material has n and V in."""
    out = [name for name, tri in gm_band.PRESETS.items()
           if gm_band.band_figures(db, glass_id, tri) is not None]
    if VISIBLE not in out and None not in (
            db.property_value(glass_id, "refractive_index_nd"),
            db.property_value(glass_id, "abbe_number_vd")):
        out.insert(0, VISIBLE)
    return out


def _siblings(db, keys: dict, usable: pd.Series) -> dict:
    """material -> its literature pages that can stand for it. Only those:
    another entry of the material, such as a mirror's, is not used for it,
    and neither is a thin film's absorption, which is not the crystal's."""
    from glassmatch.material_properties import states_bulk
    g = db.glasses
    bulk = {i: states_bulk(i, n, f) for i, n, f in zip(
        g["glass_id"].astype(str), g["glass_name"], g["glass_family"].astype(str))}
    out = {}
    for gid in _literature(db):
        if usable.get(gid, False) and bulk[gid]:
            out.setdefault(keys[gid], []).append(gid)
    return out


def _literature(db) -> list:
    g = db.glasses
    return list(g["glass_id"].astype(str)[g["manufacturer_id"].astype(str)
                                          == same_material.LITERATURE])


def _number(v) -> float:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return float("nan")
    return v if np.isfinite(v) else float("nan")


class Shared:
    """What a search works out that does not depend on the original: whole
    columns, and each material's own values. Give the same one to several
    searches of one database and thickness (glassmatch.material_list) and it
    is worked out once; the answers are the same."""

    def __init__(self, db, thickness_mm: float = 10.0):
        self.db, self.thickness_mm = db, float(thickness_mm)
        self._index, self._transmits, self._figures = {}, {}, {}

    @cached_property
    def summary(self) -> pd.DataFrame:
        return self.db.summary_frame().set_index("glass_id", drop=False)

    @cached_property
    def keys(self) -> pd.Series:
        return pd.Series(gm_band.material_keys(self.db)).reindex(self.summary.index)

    @cached_property
    def usable(self) -> pd.Series:
        return _isotropic_room_pages(self.db).reindex(self.summary.index,
                                                      fill_value=True)

    @cached_property
    def pages(self) -> dict:
        return _siblings(self.db, self.keys.to_dict(), self.usable)

    @cached_property
    def durability(self) -> dict:
        return durability.grades(self.db)

    def index(self, triad) -> pd.DataFrame:
        if triad not in self._index:
            self._index[triad] = _index_table(self.db, self.summary, triad)
        return self._index[triad]

    @cached_property
    def literature(self) -> set:
        return set(_literature(self.db))

    def transmits(self, g, triad) -> tuple:
        """(internal transmittance over the band, basis); triad None: visible.
        Literature pages answer for each other; no other entry gives or takes."""
        if (g, triad) not in self._transmits:
            lo_um, hi_um = ((0.4, 0.7) if triad is None
                            else (triad[0] / 1000.0, triad[2] / 1000.0))
            self._transmits[g, triad] = _transmission(
                self.db, g, lo_um, hi_um, self.thickness_mm,
                [p for p in self.pages.get(self.keys[g], []) if p != g]
                if g in self.literature else [])
        return self._transmits[g, triad]

    def figure(self, g, metric: str, triad):
        """One value, so that a goal costs no more than its own property: a
        number, or the grades of a property in goals.GRADED."""
        at = (g, metric, triad)
        if at not in self._figures:
            self._figures[at] = self._figure(*at)
        return self._figures[at]

    def _figure(self, g, metric, triad):
        if metric == "supply":
            return supply.grades(self.summary.loc[g])
        if metric in gm_goals.GRADED:
            return self.durability.get(g, {}).get(metric, {})
        if metric == "transmission":
            return _number(self.transmits(g, triad)[0])
        if metric == "uv_edge":
            return _uv_edge(self.db, g, self.thickness_mm)
        if metric == "dn_dt" and triad is not None:
            from glassmatch.thermal import dn_dt
            return _number(dn_dt(self.db, g, triad[1], 20.0, 40.0,
                                 absolute=True)["dn_dt"])
        return (_number(self.summary.at[g, metric])
                if metric in self.summary.columns else float("nan"))


def default_band(db, glass_id: str, thickness_mm: float = 10.0,
                 shared: Shared | None = None):
    """The band to compare a material in when none is asked for: None (the
    visible) for a glass with catalog n_d and V_d; for an IR material or a
    crystal the first of AUTO_BANDS it has an index in, passing over those
    where it is known to transmit less than half."""
    gid = str(glass_id)
    row = db.get_glass_row(gid)
    have = bands_with_index(db, gid)
    catalog = db.property_value(gid, "refractive_index_nd") is not None
    if (catalog and str(row.get("material_class")) not in IR_CLASSES) or not have:
        return None
    shared = shared or Shared(db, thickness_mm)
    order = [n for b in AUTO_BANDS for n in have if n.startswith(b)]
    for name in order:
        tri = gm_band.PRESETS[name]
        t, _ = shared.transmits(gid, tri)
        if t is None or t >= 50.0:
            return None if name == VISIBLE else tri
    return None if order[0] == VISIBLE else gm_band.PRESETS[order[0]]


def _uv_edge(db, gid: str, thickness_mm: float) -> float:
    """Wavelength (nm) where internal transmittance reaches 80 %."""
    from glassmatch.derived import transmission_figures
    at = db._positions("transmission").get(gid)
    if at is None:
        return float("nan")
    t = transmission_figures({gid: db.transmission.iloc[at]}, thickness_mm)
    return _number(t["uv_edge_int80_calc"].iloc[0]) if len(t) else float("nan")


def find_alternatives(db, glass_id: str, band="auto", limits: dict | None = None,
                      *, include_mirrors: bool = False,
                      include_obsolete: bool = False, same_maker: bool = True,
                      thickness_mm: float = 10.0, goals=None,
                      shared: Shared | None = None) -> Alternatives:
    """Alternatives to `glass_id`, closest first.

    band: "auto" (default_band), None for the visible (n_d, V_d), or a
    (short, mid, long) triad in nm. limits: overrides of default_limits, by
    PROPERTIES key. include_mirrors / include_obsolete also offer materials
    known only from a third-party mirror of unknown date / no longer made.
    goals: what an alternative must improve on - names from goals.GOALS,
    "name=amount" strings, or {name: least improvement}. shared: see Shared.
    """
    gid = str(glass_id)
    shared = shared or Shared(db, thickness_mm)
    if shared.db is not db or shared.thickness_mm != float(thickness_mm):
        raise ValueError("shared is for another database or thickness")
    summary = shared.summary
    if gid not in summary.index:
        raise LookupError(f"no material with id {gid!r}")
    unknown = set(limits or {}) - set(PROPERTIES)
    if unknown:
        raise ValueError(f"no limit named {', '.join(sorted(unknown))}; "
                         f"known: {', '.join(PROPERTIES)}")
    goals = gm_goals.parse(goals)
    triad = (default_band(db, gid, thickness_mm, shared) if isinstance(band, str)
             else None if band is None else tuple(float(w) for w in band))
    if triad == gm_band.PRESETS[VISIBLE]:
        triad = None
    index = shared.index(triad)
    base = index.loc[gid]
    lim = {**default_limits(triad, _number(base["v"])),
           **{k: float(v) for k, v in (limits or {}).items()}}
    result = Alternatives(gid, {}, triad, lim, float(thickness_mm),
                          pd.DataFrame(columns=COLUMNS), goals=goals)
    if not (np.isfinite(_number(base["n"])) and np.isfinite(_number(base["v"]))):
        have = bands_with_index(db, gid)
        result.reason = (f"{gid} has no index over {result.band_label}, so "
                         "nothing can be compared there; "
                         + ("it has one in: " + ", ".join(have) if have
                            else "it has none in any preset band"))
        return result

    # Index and dispersion first: everything below is per material.
    keys, usable = shared.keys, shared.usable
    away = np.maximum((index["n"] - base["n"]).abs() / max(lim["n"], 1e-12),
                      (index["v"] - base["v"]).abs() / max(lim["v"], 1e-12))
    far = np.inf if triad and triad[1] >= IR_FROM_NM else OUTSIDE_FACTOR + 1e-9
    could = away.notna() & usable & (keys != keys[gid])
    if not same_maker:
        could &= summary["manufacturer_id"] != summary.loc[gid, "manufacturer_id"]
    pool = could & (away <= far)
    mirror = summary["data_tier"] == "unverified_mirror"
    left_out = {}
    for name, drop, on in (
            ("obsolete", summary["status"] == "obsolete", not include_obsolete),
            ("mirror", mirror, not include_mirrors)):
        left_out[name] = drop & on
        if on:
            near = pool & (away <= 1 + 1e-9)
            # Materials, not entries, and none that is listed all the same.
            result.hidden[name] = len(set(keys[near & drop])
                                      - set(keys[near & ~drop]))
            pool &= ~drop

    graded = gm_goals.GRADED if any(gm_goals.GOALS[n].graded for n in goals) else ()

    def figure(g, metric):
        return shared.figure(g, metric, triad)

    def values(g) -> dict:
        return {**{k: _number(index.at[g, k]) for k in ("n", "v", "p")},
                **{k: figure(g, k) for k in ("density", "cte", "tg", "dn_dt",
                                             "transmission", "relative_cost")},
                "uv_edge": figure(g, "uv_edge") if goals else float("nan"),
                **{k: figure(g, k) for k in graded},
                "n_basis": index.at[g, "n_basis"],
                "transmission_basis": shared.transmits(g, triad)[1]}

    def suggest() -> list:
        """What to change. With goals, no further out than the list itself
        looks: each material beyond would have to be measured first."""
        rows = could & (away <= far) if goals else could
        at = summary.index[rows]
        near = pd.DataFrame({
            "material": keys[at],
            "dn": (index["n"] - base["n"]).abs()[at],
            "dv": (index["v"] - base["v"]).abs()[at],
            **{k: left_out[k][at] for k in left_out}}, index=at)

        def name(g) -> str:
            return (keys[g].removeprefix("RII:")
                    if same_material.is_compound(keys[g]) else
                    f"{summary.at[g, 'glass']} ({summary.at[g, 'manufacturer_id']})")
        return gm_relax.suggest(
            near, lim, dict(limits or {}), goals,
            lambda g, n: gm_goals.gain(n, a[gm_goals.GOALS[n].metric],
                                       figure(g, gm_goals.GOALS[n].metric)),
            name)

    from glassmatch.supply import supply_text
    identity = ("glass_id", "glass", "manufacturer", "manufacturer_id",
                "material_class", "status")
    a = values(gid)
    result.original = {**{c: summary.at[gid, c] for c in identity}, **a}
    inside = pool & (away <= 1 + 1e-9)
    states = {}
    if goals:
        lacking = [gm_goals.GOALS[n].label for n in goals
                   if not gm_goals.has_value(a[gm_goals.GOALS[n].metric])]
        limit = [c for n, step in goals.items()
                 if (c := gm_goals.ceiling(n, a[gm_goals.GOALS[n].metric], step))]
        if lacking or limit:
            why = ([f"has no value for {', '.join(lacking)}"] if lacking else []) + limit
            result.reason = (f"{gid} {' and '.join(why)}, so "
                             "nothing can be shown to improve on it")
            result.suggestions = suggest()
            if not result.suggestions:
                result.reason += f"; {gm_relax.NOTHING_HELPS}"
            return result
        asked = [gm_goals.GOALS[n].metric for n in goals]
        states = {g: gm_goals.state(goals, a, {m: figure(g, m) for m in asked})
                  for g in summary.index[pool]}
        better = pd.Series({g: st is not None for g, st in states.items()},
                           dtype=bool).reindex(summary.index, fill_value=False)
        # Materials, and none that meets the goals by another entry.
        result.hidden["goal"] = len(set(keys[inside & ~better])
                                    - set(keys[inside & better]))
        pool, inside = pool & better, inside & better
    ids = list(summary.index[inside])
    # Only what is known to meet the goals makes a list long enough.
    materials = {keys[g] for g in ids if states.get(g, "met") == "met"}
    none_inside = not materials
    for g in away[pool & ~inside].sort_values(kind="stable").index:
        if len(materials) >= MIN_SHOWN:
            break
        if keys[g] not in materials and states.get(g, "met") == "met":
            materials.add(keys[g])
            ids.append(g)
    if none_inside:
        result.suggestions = suggest()
        result.reason = (
            "nothing inside the index and dispersion limits is known to meet "
            "the goals" if inside.any() else
            "nothing " + ("that meets the goals " if goals else "")
            + "is inside the index and dispersion limits")
        if len(ids) > inside.sum():
            result.reason += "; the nearest outside them are shown"
        elif goals:
            result.reason += ", nor inside " + (
                "any wider ones" if np.isinf(far)
                else f"limits {OUTSIDE_FACTOR:g} times wider")
        if not result.suggestions:
            result.reason += f"; {gm_relax.NOTHING_HELPS}"

    # A verified entry stands for its material, unless only the mirror's
    # figures are known to meet the goals.
    verified = {(keys[g], states.get(g, "met")) for g in ids if not mirror[g]}
    ids = [g for g in ids if not mirror[g]
           or not verified & {(keys[g], "met"), (keys[g], states.get(g, "met"))}]

    listed = crossref.partners(db.equivalents, gid)

    rows = []
    for g in ids:
        b = values(g)
        d = {p: b[p] - a[p] for p in PROPERTIES}
        both = [p for p in PROPERTIES if np.isfinite(d[p])]
        weight = sum(PROPERTIES[p][1] for p in both)
        # An improvement that was asked for is not a difference to hold
        # against a material.
        wanted = {gm_goals.GOALS[n].metric: gm_goals.gain(
            n, a[gm_goals.GOALS[n].metric], b[gm_goals.GOALS[n].metric])
            for n in goals}
        improved = {p for p, by in wanted.items() if by > 0}
        score = sum(PROPERTIES[p][1] * (1.0 if p in improved else
                                        closeness(p, d[p], lim[p])) for p in both)
        beyond = [p for p in both if abs(d[p]) > lim[p] * (1 + 1e-9)
                  and p not in improved
                  and not (p == "transmission" and d[p] > 0)]
        s = summary.loc[g]
        rows.append({
            **{c: s[c] for c in identity}, **b,
            **{f"d_{p}": v for p, v in d.items()},
            "score": round(100.0 * score / weight, 1),
            "within_limits": bool(away[g] <= 1 + 1e-9), "n_compared": len(both),
            "differs": ", ".join(PROPERTIES[p][0] for p in beyond),
            "not_compared": ", ".join(
                [PROPERTIES[p][0] for p in PROPERTIES if p not in both]
                + (gm_goals.not_comparable(goals, a, b) if graded else [])),
            "cross_reference": listed.get(g, ""),
            "supply": supply_text(s.to_dict()),
            "_away": away[g], "_key": keys[g]})
        if goals:
            rows[-1].update(zip(("gains", "trade_offs"),
                                gm_goals.describe(goals, a, b)))
            rows[-1].update({"goals": states[g], "best_trade_off": False,
                             **{f"gain_{n}": gm_goals.gain(
                                 n, a[gm_goals.GOALS[n].metric],
                                 b[gm_goals.GOALS[n].metric]) for n in goals}})
    if rows:
        from glassmatch.matching import STATUS_RANK
        t = pd.DataFrame(rows)
        t["_status"] = t["status"].map(STATUS_RANK).fillna(len(STATUS_RANK))
        # Equal scores: the one resting on more properties, then the easier
        # to buy, then the id. Outside the limits: the nearest first.
        t["_outside"] = t["_away"].where(~t["within_limits"], 0.0)
        by = {"_outside": True, "score": False, "n_compared": False,
              "_status": True, "glass_id": True}
        columns = COLUMNS
        if goals:
            gained = [f"gain_{n}" for n in goals]
            met = t["goals"] == "met"
            # Compared as printed: a tenth of a nm is not a better UV edge.
            shown = t.loc[met, [*gained, "score"]].round(
                {f"gain_{n}": gm_goals.GOALS[n].decimals for n in goals})
            best = gm_goals.best_trade_offs(shown.to_numpy().tolist())
            t["best_trade_off"] = t.index.isin(shown.index[np.array(best, dtype=bool)])
            t["_unknown"] = ~met
            by = {"_unknown": True, "best_trade_off": False, **by}
            columns = [*COLUMNS, *GOAL_COLUMNS, *gained]
        t = t.sort_values(list(by), ascending=list(by.values()), kind="stable")
        # One crystal is one alternative, by its closest measurement.
        t = t[~t["_key"].duplicated()]
        result.table = t[columns].reset_index(drop=True)
    return result
