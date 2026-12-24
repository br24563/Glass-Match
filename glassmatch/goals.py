"""Goals for a search like "N-SF6, but lighter" (glassmatch.alternatives).

A goal names a property an alternative must improve on, and by at least how
much. Asking for one always costs something else, so every result says what
it gains and what it pays:

* gains       the change in each property asked for;
* trade-offs  every other property here that gets worse by at least its own
              step - a difference too small to ask for is too small to report;
* best trade-off  no other result is at least as good on every goal AND at
              least as close to the original, and better on one of them. It is
              a comparison, not a weighting: which of them to take is the
              designer's choice.

A property either material has no value for is unknown: never counted as met,
never as failed.
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Goal:
    metric: str             # key of the value compared
    label: str              # the property, as messages name it
    short: str              # ... and as gains / trade-offs name it
    wants: str              # "low", "high" or "small" (small in magnitude)
    step: float             # least improvement counted, unless one is given
    unit: str = ""
    decimals: int = 1
    trade_off: bool = True  # is the opposite direction a drawback?


GOALS: dict[str, Goal] = {
    "lighter": Goal("density", "density", "density", "low", 0.05, "g/cm³", 2),
    "cheaper": Goal("relative_cost", "relative cost", "cost", "low", 0.2,
                    "x reference glass"),
    "clearer": Goal("transmission", "transmission", "transmission", "high", 0.5,
                    "points"),
    "uv": Goal("uv_edge", "UV edge", "UV edge", "low", 2.0, "nm", 0),
    "low-cte": Goal("cte", "CTE", "CTE", "low", 0.3, "1e-6/K"),
    "low-dndt": Goal("dn_dt", "dn/dT", "|dn/dT|", "small", 0.3, "1e-6/K"),
    # A higher T_g is a drawback only to someone moulding the glass.
    "low-tg": Goal("tg", "T_g", "T_g", "low", 10.0, "°C", 0, trade_off=False),
}
LABELS = {
    "lighter": "Lighter", "cheaper": "Cheaper",
    "clearer": "Higher transmission in the band",
    "uv": "Better UV transmission (edge at 80 % internal)",
    "low-cte": "Lower CTE", "low-dndt": "Smaller |dn/dT|",
    "low-tg": "Lower T_g (moulding)",
}
COST_NOTE = ("Relative cost is each maker's figure against its own reference "
             "glass (N-BK7, S-BSL7, H-K9L), not a price; only SCHOTT, OHARA and "
             "CDGM publish one.")


def parse(goals) -> dict:
    """{"name": least improvement} from names, "name=amount" strings or a
    mapping (None for the default step). ValueError for anything else."""
    items = (goals.items() if isinstance(goals, dict)
             else (str(g).partition("=")[::2] for g in goals or ()))
    out = {}
    for name, amount in items:
        if name not in GOALS:
            raise ValueError(f"unknown goal {name!r}; known: {', '.join(GOALS)}")
        try:
            step = GOALS[name].step if amount in (None, "") else float(amount)
        except ValueError:
            step = math.nan
        if not (step > 0 and math.isfinite(step)):
            raise ValueError(f"{name} needs a positive amount "
                             f"({GOALS[name].unit}), got {amount!r}")
        out[name] = step
    return out


def gain(name: str, original: float, other: float) -> float:
    """How much better `other` is than `original`: positive for an
    improvement, NaN when either has no value."""
    wants = GOALS[name].wants
    if wants == "small":
        original, other = abs(original), abs(other)
    return round(other - original if wants == "high" else original - other, 9)


def state(goals: dict, original: dict, other: dict) -> str | None:
    """"met"; "unknown: ..." naming the properties with no value; or None
    when a goal is known not to be met."""
    unknown = []
    for name, step in goals.items():
        g = gain(name, original[GOALS[name].metric], other[GOALS[name].metric])
        if g != g:
            unknown.append(GOALS[name].label)
        elif g < step:
            return None
    return "unknown: " + ", ".join(unknown) if unknown else "met"


def _change(name: str, by: float) -> str:
    g = GOALS[name]
    change = by if g.wants == "high" else -by
    unit = " nm" if g.unit == "nm" else ""
    return f"{g.short} {change:+.{g.decimals}f}{unit}"


def describe(goals: dict, original: dict, other: dict) -> tuple:
    """(gains, trade-offs) as text: the change in each property asked for,
    and every other one that gets worse by at least its step."""
    got, paid = [], []
    for name, g in GOALS.items():
        by = gain(name, original[g.metric], other[g.metric])
        if by != by:
            continue
        if name in goals:
            got.append(_change(name, by))
        elif g.trade_off and by <= -g.step:
            paid.append(_change(name, by))
    return ", ".join(got), ", ".join(paid)


def best_trade_offs(rows: list) -> list:
    """For rows of figures where more is better, whether no other row is at
    least as good in every figure and better in one."""
    return [not any(all(x >= y for x, y in zip(other, row)) and tuple(other) != tuple(row)
                    for other in rows)
            for row in rows]
