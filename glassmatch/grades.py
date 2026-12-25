"""Values that are places on a scale - a resistance class, a melt frequency -
and mean something only on that scale (glassmatch.durability, .supply).

A material's grades are {scale: Grade}. Two materials are compared on the
scales they share and on no other: with none in common the difference is
unknown (NaN), never zero.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

NAN = float("nan")


@dataclass(frozen=True)
class Grade:
    rank: int                   # place on the scale, 0 the best
    text: str                   # as the maker prints it
    last: int | None = None     # the worst place, when a range is given
    change: int | None = None   # ISO's second digit; None when not given
    what: str = ""              # said before the text ("melt frequency ")
    # True where being equal says nothing: both still made, no more is known.
    silent: bool = False

    @property
    def worst(self) -> int:
        return self.rank if self.last is None else self.last


def difference(a: Grade, b: Grade) -> float:
    """Places by which b is better than a. Within one class, the second digit
    counts as tenths. NaN when a range leaves it open."""
    least, most = a.rank - b.worst, a.worst - b.rank
    if least > 0:
        return float(least)
    if most < 0:
        return float(most)
    if least != most or (a.silent and b.silent):
        return NAN
    if a.change is None or b.change is None:
        return 0.0
    return (a.change - b.change) / 10


def differences(a: dict, b: dict) -> dict:
    """{scale: places better} on the scales where that is known."""
    out = {k: difference(a[k], b[k]) for k in a if k in b}
    return {k: d for k, d in out.items() if d == d}


def gain(a: dict, b: dict) -> float:
    """How much better b is than a: the largest improvement on any scale they
    share, unless b is a whole place or more worse on another - then that."""
    by = differences(a, b).values()
    if not by:
        return NAN
    low, high = min(by), max(by)
    return low if low <= -1 or high <= 0 else high


def best(a: dict) -> bool:
    """Is there no better place on any of its scales?"""
    return all(g.worst == 0 for g in a.values())


def within_class(a: dict) -> float:
    """The most that can be gained without leaving a class: its second digit."""
    return max(((g.change or 0) / 10 for g in a.values()), default=0.0)


def change_text(a: dict, b: dict) -> str:
    """'52.3 to 2 (ISO 8424)' for each shared scale on which they differ."""
    return ", ".join(
        f"{a[k].what}{a[k].text} to {b[k].text}" + (f" ({k})" if k else "")
        for k, d in differences(a, b).items() if d and math.isfinite(d))
