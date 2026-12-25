"""Supply-risk flags: catalog facts that make a glass hard to buy.

Reasons, never a score. Each flag is a stated fact from the catalog, worded
in the terms its source defines:

* high    - obsolete (no longer produced); known only from a third-party
            mirror of unknown date (data tier "unverified_mirror").
* caution - inquiry / special / melt status (made on request or in
            campaigns); the lowest production frequency in the maker's own
            scale (CDGM "D": melted every 2+ years; HIKARI "D": least
            frequent; SUMITA "C": low); relative cost >= 10 times the maker's reference glass
            (the .agf / workbook figure, relative to N-BK7, S-BSL7, H-K9L ...
            as each maker defines it - not comparable across makers beyond
            that).

Things the data does not hold (hygroscopic crystals, export control, lead
time) are not guessed.

"Easier supply" (glassmatch.goals) is a comparison of what the makers state,
on the scales where two statements mean the same (grades()):

* still made against no longer made, at any maker;
* melt frequency, within CDGM (MA, A, B, C, D), within HIKARI (A, B, C, D) and
  within SUMITA (A very high, B high, C low): CDGM counts melts a year, the
  others say "high" or "low", so not between them. SUMITA leaves most glasses
  without a letter and asks to be contacted; those are unknown;
* kept as a preferred glass against made on request ("inquiry", "special
  order"), within SCHOTT and within OHARA, who state both.

"Preferred", "standard" and "special" are otherwise flags each maker sets by
its own rule, and two glasses that are both still made are not equal in
supply: there the answer is unknown. Cost is not supply. A mirror of unknown
date can say that a glass is gone, not that it is still made.
"""
from __future__ import annotations

import math

from glassmatch.grades import Grade

COST_CAUTION = 10.0
FREQUENCY_MEANING = {
    "CDGM": {"D": "melted every 2+ years (CDGM melt frequency D)"},
    "HIKARI": {"D": "least frequent production (HIKARI production frequency D)"},
    "SUMITA": {"C": "low frequency of production (SUMITA production frequency C)"},
}
STATUS_TEXT = {
    "obsolete": ("high", "no longer produced (catalog status: obsolete)"),
    "inquiry": ("caution", "available on request only (catalog status: inquiry)"),
    "special": ("caution", "special production (catalog status: special)"),
    "melt": ("caution", "melted to order (catalog status: melt)"),
}


# Best first. "NEW" (CDGM) is no frequency.
FREQUENCY_SCALE = {"CDGM": ("MA", "A", "B", "C", "D"), "HIKARI": ("A", "B", "C", "D"),
                   "SUMITA": ("A", "B", "C")}
# SCHOTT: preferred glasses are usually in stock, inquiry glasses are made to
# order (Optical Glass 2020 pocket catalog, sections 9.1 and 9.2; the sheets of
# its workbook). OHARA: the glasses its .agf marks preferred against those of its
# special-order workbook.
ON_REQUEST = {"SCHOTT": ("preferred", "inquiry"), "OHARA": ("preferred", "inquiry")}
_MADE = ""          # the scale all makers share; it needs no name


def grades(row) -> dict:
    """{scale: Grade} of one summary row: what its maker states about supply."""
    status, maker = str(row.get("status") or ""), str(row.get("manufacturer_id") or "")
    if status == "obsolete":
        return {_MADE: Grade(1, "no longer made")}
    if row.get("data_tier") != "manufacturer":
        return {}
    out = {_MADE: Grade(0, "still made", silent=True)}
    freq = str(row.get("production_frequency") or "").strip().upper()
    scale = FREQUENCY_SCALE.get(maker, ())
    if freq in scale:
        out[maker] = Grade(scale.index(freq), freq, what="melt frequency ")
    if status in ON_REQUEST.get(maker, ()):
        rank = ON_REQUEST[maker].index(status)
        out[maker] = Grade(rank, ("preferred glass", "on request")[rank])
    return out


def why_unknown(a: dict, b: dict) -> str:
    """Why two materials' grades say nothing about each other."""
    if not a or not b:
        return "nothing stated by the maker itself"
    return "the makers' statements cannot be compared"


def supply_flags(row) -> list:
    """[(level, text), ...] for one summary row (a dict or Series)."""
    get = row.get
    out = []
    st = str(get("status") or "")
    if st in STATUS_TEXT:
        out.append(STATUS_TEXT[st])
    if get("data_tier") == "unverified_mirror":
        out.append(("high", "known only from a third-party mirror of unknown "
                            "date - it may no longer be made, or made to "
                            "these numbers"))
    freq = str(get("production_frequency") or "").strip().upper()
    meaning = FREQUENCY_MEANING.get(str(get("manufacturer_id") or ""), {}).get(freq)
    if meaning:
        out.append(("caution", meaning))
    try:
        cost = float(get("relative_cost"))
    except (TypeError, ValueError):
        cost = math.nan
    if cost == cost and cost >= COST_CAUTION:
        out.append(("caution", f"relative cost {cost:g} x the maker's reference "
                               "glass"))
    return out


def supply_text(row) -> str:
    """Short one-cell summary: 'HIGH: ...; caution: ...', or ''."""
    flags = supply_flags(row)
    hi = [t for lv, t in flags if lv == "high"]
    ca = [t for lv, t in flags if lv == "caution"]
    parts = ([f"HIGH: {'; '.join(hi)}"] if hi else []) + \
            ([f"caution: {'; '.join(ca)}"] if ca else [])
    return " | ".join(parts)


def supply_column(summary) -> dict:
    """glass_id -> supply_text for every row of a summary frame."""
    return {r["glass_id"]: supply_text(r)
            for r in summary.to_dict(orient="records")}
