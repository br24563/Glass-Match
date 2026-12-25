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

Durability and supply are grades on scales, not numbers (glassmatch.grades):
two materials are compared only on the scales they share, and are unknown to
each other without one. They are among the trade-offs only when one of them is
asked for.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from glassmatch import durability, grades, supply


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
    graded: bool = False    # {scale: Grade} instead of a number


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
    **{f"{attack}-resistant": Goal(attack, label, label, "low", 1.0, "class", 0,
                                   graded=True)
       for attack, label in durability.ATTACKS.items()},
    "easier-supply": Goal("supply", "supply", "supply", "low", 1.0, "step", 0,
                          graded=True),
}
GRADED = {g.metric for g in GOALS.values() if g.graded}
LABELS = {
    "lighter": "Lighter", "cheaper": "Cheaper",
    "clearer": "Higher transmission in the band",
    "uv": "Better UV transmission (edge at 80 % internal)",
    "low-cte": "Lower CTE", "low-dndt": "Smaller |dn/dT|",
    "low-tg": "Lower T_g (moulding)",
    "acid-resistant": "More resistant to acid",
    "alkali-resistant": "More resistant to alkali and detergent",
    "climate-resistant": "More resistant to humid air and water",
    "stain-resistant": "More resistant to staining",
    "easier-supply": "Easier supply (as the makers state it)",
}
COST_NOTE = ("Relative cost is each maker's figure against its own reference "
             "glass (N-BK7, S-BSL7, H-K9L), not a price; only SCHOTT, OHARA and "
             "CDGM publish one.")
DURABILITY_NOTE = ("A lower class resists better. Classes are compared only within "
                   "one test, named in brackets; makers that test differently "
                   "cannot be compared, which is said, not guessed.")
SUPPLY_NOTE = ("Supply compares what makers state: still made or not, CDGM's, "
               "HIKARI's and SUMITA's own melt frequency, and SCHOTT's and OHARA's "
               "glasses made on request. It is not availability or lead time: ask the maker.")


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


def notes(goals) -> list:
    """What to know to read the answer to these goals."""
    asked = {GOALS[n].metric for n in goals if GOALS[n].graded}
    # Once one is asked for, the others are among the trade-offs.
    return [DURABILITY_NOTE, SUPPLY_NOTE] if asked else []


def not_compared_heading(goals) -> str:
    """Two tests that differ are not a lack of data."""
    return "not compared" if notes(goals) else "not compared (no data)"


def has_value(value) -> bool:
    return bool(value) if isinstance(value, dict) else math.isfinite(value)


def ceiling(name: str, original, step: float = 1.0) -> str:
    """Why nothing can improve on this value by `step`, or "" when something can."""
    if (not GOALS[name].graded or not original or not grades.best(original)
            or grades.within_class(original) >= step):
        return ""
    if GOALS[name].metric == "supply":
        return ("is still made, and its maker states nothing about supply that "
                "could be better")
    return (f"is in the best class for {GOALS[name].label} in every test it has "
            f"({', '.join(original)})")


def unknown_text(name: str, original, other) -> str:
    """The property that cannot be compared, and why if that needs saying."""
    g = GOALS[name]
    if not g.graded:
        return g.label
    why = supply.why_unknown if g.metric == "supply" else durability.why_unknown
    return f"{g.label} ({why(original, other)})"


def gain(name: str, original, other) -> float:
    """How much better `other` is than `original`: positive for an
    improvement, NaN when either has no value or the two have none that can
    be compared."""
    if GOALS[name].graded:
        return grades.gain(original, other)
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
            unknown.append(unknown_text(name, original[GOALS[name].metric],
                                        other[GOALS[name].metric]))
        elif g < step:
            return None
    return "unknown: " + ", ".join(unknown) if unknown else "met"


def _number_change(name: str, by: float) -> str:
    g = GOALS[name]
    change = by if g.wants == "high" else -by
    unit = " nm" if g.unit == "nm" else ""
    return f"{g.short} {change:+.{g.decimals}f}{unit}"


def _shown(goals: dict) -> dict:
    """The goals whose properties are looked at when these are asked for."""
    some = any(GOALS[n].graded for n in goals)
    return {n: g for n, g in GOALS.items() if some or not g.graded}


def not_comparable(goals: dict, original: dict, other: dict) -> list:
    """The graded properties not asked for that say nothing about each other."""
    return [unknown_text(n, original[g.metric], other[g.metric])
            for n, g in _shown(goals).items() if g.graded and n not in goals
            and math.isnan(gain(n, original[g.metric], other[g.metric]))]


def describe(goals: dict, original: dict, other: dict) -> tuple:
    """(gains, trade-offs) as text: the change in each property asked for,
    and every other one that gets worse by at least its step."""
    got, paid = [], []

    def _change(name, by):
        g = GOALS[name]
        if g.graded:
            return f"{g.short} " + grades.change_text(original[g.metric],
                                                      other[g.metric])
        return _number_change(name, by)

    for name, g in _shown(goals).items():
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
