"""What to change when a search for alternatives finds nothing
(glassmatch.alternatives): which limit, goal or source of data to relax, the
value to set, and what that adds.

* Each suggestion is ONE change. Repeating the search with it, everything else
  as it was, gives the materials it promises.
* A limit is the smallest that adds a material, rounded up to two figures; a
  goal's least improvement is the largest one a material inside the limits
  offers, rounded down to the goal's decimals.
* Both limits together are suggested only when neither alone is enough.
* A material with no value for a goal is never counted as meeting it.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from glassmatch import goals as gm_goals

MAX_SHOWN = 4
NOTHING_HELPS = ("no single change of a limit, a goal or the materials included "
                 "would add any")
_EDGE = 1 + 1e-9                          # as find_alternatives draws a limit
_FINEST = {"n": 1e-4, "v": 0.01}          # no limit is given finer than this
_LIMIT = {"n": "index limit", "v": "V limit"}
# Changes that are no matter of degree, placed among those that are: other
# data or other stock as a limit three times as wide, giving up a goal last.
_RANK = {"mirror": 3.0, "obsolete": 3.0, "drop goal": math.inf}


@dataclass
class Suggestion:
    """`settings` are the arguments of find_alternatives to replace."""
    kind: str               # "n", "v", "n+v", "goal", "drop goal", "mirror", "obsolete"
    settings: dict
    change: str                                 # what to do, in words
    adds: str                                   # what it adds, in words
    n_materials: int                            # distinct materials
    closest: list = field(default_factory=list)     # glass_ids, at most two
    factor: float | None = None                 # how many times wider / smaller
    goal: str = ""                              # the goal changed, if one is

    @property
    def text(self) -> str:
        return f"{self.change}: {self.adds}"


def round_up(x: float, finest: float) -> float:
    """x rounded up to two significant figures, no finer than `finest`."""
    digits = 1 - math.floor(math.log10(x))
    digits = min(digits, round(-math.log10(finest)))
    return round(math.ceil(x * 10.0 ** digits - 1e-9) / 10.0 ** digits, max(digits, 0))


def _round_down(x: float, decimals: int) -> float:
    return round(math.floor(x * 10 ** decimals + 1e-9) / 10 ** decimals, decimals)


def rank_of(s: Suggestion) -> float:
    return _RANK.get(s.kind, s.factor)


def rank(suggestions: list, top: int = MAX_SHOWN) -> list:
    """The smallest relative change first."""
    return sorted(suggestions, key=rank_of)[:top]


def _times(factor: float, word: str) -> str:
    if factor < 1.5:
        return ""
    return f", {factor:.2g} times {word}" if factor < 100 else f", {factor:,.0f} times {word}"


def _amount(x: float, unit: str) -> str:
    """0.05 g/cm³; 0.4e-6/K; a relative cost has no unit."""
    if unit.startswith("1e"):
        return f"{x:g}{unit[1:]}"
    return f"{x:g}" if not unit or unit.startswith("x ") else f"{x:g} {unit}"


def suggest(near: pd.DataFrame, limits: dict, asked: dict, goals: dict, gain,
            name_of) -> list:
    """Suggestions, the most useful first.

    near: the materials that could be offered, by glass_id: `material` (one
    crystal has several pages), `dn` and `dv` (absolute differences), and
    `obsolete` / `mirror`, True where that is why it is left out now.
    limits: those in force; asked: those the user set. gain(glass_id, goal):
    improvement on the original, NaN when not known. name_of(glass_id): the
    material's name, for the text.
    """
    away = {k: near[f"d{k}"] / max(limits[k], 1e-12) for k in ("n", "v")}
    distance = np.maximum(away["n"], away["v"])
    inside = {k: a <= _EDGE for k, a in away.items()}
    within = inside["n"] & inside["v"]
    shown = ~near["obsolete"] & ~near["mirror"]
    out = []

    def meets(rows, wanted) -> pd.Index:
        ids = near.index[rows]
        if not wanted:
            return ids
        return pd.Index([g for g in ids if all(gain(g, n) >= step
                                               for n, step in wanted.items())],
                        dtype=object)

    def add(kind, settings, change, ids, factor=None, goal="", note=""):
        ids = distance[ids].sort_values(kind="stable").index
        ids = ids[~near.loc[ids, "material"].duplicated()]
        first = list(ids[:2])
        names = " and ".join(name_of(g) for g in first)
        adds = (f"adds {names}" if len(ids) <= 2 else
                f"adds {len(ids)} materials, the closest {names}")
        out.append(Suggestion(kind, settings, change, adds + note, len(ids),
                              first, factor, goal))

    def widen(kind, ids):
        """Limits `kind` just wide enough for the nearest of `ids`."""
        nearest = distance[ids].idxmin()
        new = {k: round_up(near.at[nearest, f"d{k}"], _FINEST[k])
               for k in kind.split("+")}
        rows = shown.copy()
        for k in ("n", "v"):
            rows &= near[f"d{k}"] <= new[k] * _EDGE if k in new else inside[k]
        factor = max(new[k] / max(limits[k], 1e-12) for k in new)
        words = " and the ".join(f"{_LIMIT[k]} to {v:g} (now {limits[k]:.3g}"
                                 f"{_times(v / max(limits[k], 1e-12), 'as wide')})"
                                 for k, v in new.items())
        add(kind, {"limits": {**asked, **new}}, f"Set the {words}",
            meets(rows, goals), factor)

    for k, other in (("n", "v"), ("v", "n")):
        ids = meets(shown & inside[other], goals)
        if len(ids):
            widen(k, ids)
    if not out:
        ids = meets(shown, goals)
        if len(ids):
            widen("n+v", ids)

    for name, step in goals.items():
        g = gm_goals.GOALS[name]
        rest = {n: s for n, s in goals.items() if n != name}
        ids = meets(shown & within, rest)
        if not len(ids):
            continue
        gains = pd.Series([gain(i, name) for i in ids], index=ids, dtype=float)
        best = gains.max()
        new = _round_down(best, g.decimals) if best > 0 else 0.0
        fewer = 0
        if 0 < new < step:
            add("goal", {"goals": {**goals, name: new}},
                f"Ask for {'an' if g.label.startswith('a') else 'a'} {g.label} "
                f"improvement of only "
                f"{_amount(new, g.unit)} (now {step:g}{_times(step / new, 'as much')})",
                ids[gains >= new], step / new, name)
            fewer = out[-1].n_materials
        # Giving a goal up has to add more than asking less of it.
        if near.loc[ids, "material"].nunique() > fewer:
            add("drop goal", {"goals": rest}, f"Drop the {g.label} goal", ids,
                goal=name, note=f"; none is known to improve {g.label} by "
                                f"{_amount(step, g.unit)}")

    for kind, other, setting, change in (
            ("mirror", "obsolete", "include_mirrors",
             "Include mirror-only materials (their data is from a third-party "
             "copy of unknown date)"),
            ("obsolete", "mirror", "include_obsolete",
             "Include obsolete materials (no longer made)")):
        ids = meets(near[kind] & ~near[other] & within, goals)
        if len(ids):
            add(kind, {setting: True}, change, ids)
    return rank(out)
