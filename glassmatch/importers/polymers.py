"""Optical polymers from the maker's own grade sheet.

Only Zeon's sheets are read: the other makers' terms forbid reuse or could not
be read (docs/VALIDATION.md). `zeon` takes the text of one ZEONEX optical
grade sheet and returns

  grade       the grade name
  properties  {stored property: (value, unit, note)}
  remark      what the sheet states that has no property to hold it

The sheet prints one index, n_d, and no Abbe number: nothing is derived from
it. A value that is not printed is absent; nothing is converted but units.
"""
from __future__ import annotations

import re

TYPICAL = "Typical value, not a specification."


def _find(text: str, pattern: str, what: str) -> str:
    m = re.search(pattern, text, re.M)
    if not m:
        raise ValueError(f"'{what}' is not on the sheet as expected")
    return m.group(1)


def zeon(text: str) -> dict:
    grade = _find(text, r"^ZEONEX\W*\s+(\S+)\s*$", "ZEONEX grade")
    if not re.search(r"^Optical Grade\s*$", text, re.M):
        raise ValueError(f"{grade}: not an 'Optical Grade' sheet")
    nd = _find(text, r"^Refractive index (\d\.\d+) nd ASTM D542", "Refractive index")
    sg = _find(text, r"^Specific gravity (\d\.\d+) - ASTM D792", "Specific gravity")
    tg = _find(text, r"^Glass transition temperature (\d+) \S+ JIS K7121",
               "Glass transition temperature")
    cte = _find(text, r"^Coefficient of thermal expansion (\d+) x 10-5 cm/cm",
                "Coefficient of thermal expansion")
    water = _find(text, r"^Water absorption \(23 \S+\) (<?[\d.]+) % ASTM D570",
                  "Water absorption")
    light = _find(text, r"^Light transmittance (\d+) % ASTM D1003",
                  "Light transmittance")
    return {
        "grade": grade,
        "properties": {
            "refractive_index_nd": (float(nd), "", (
                f"{TYPICAL} n_d, ASTM D542; temperature not stated.")),
            "density": (float(sg), "g/cm3", (
                f"{TYPICAL} Specific gravity, ASTM D792.")),
            "tg": (int(tg), "C", (
                f"{TYPICAL} Glass transition by DSC (JIS K7121).")),
            "cte": (int(cte) * 10, "1e-6/K", (
                f"{TYPICAL} Linear, ASTM E831; temperature range not stated.")),
        },
        "remark": (f"Water absorption {water} % (23 C, saturated, ASTM D570). "
                   f"Luminous transmittance {light} % (ASTM D1003, thickness not "
                   "stated; a white-light total, not a spectrum)."),
    }
