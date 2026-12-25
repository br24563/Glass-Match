"""Chemical durability: which test each maker's classes come from, and which
of them can be compared.

Makers test glass in different ways and number the results alike. A class 2
in one test says nothing about a class 2 in another, and the same property
name in properties.csv does not mean the same test: the "climate" field of a
.agf file is a haze test in a climate chamber at SCHOTT, another one at SUMITA
and, at HOYA, the loss of mass of powdered glass in boiling water.

USES is the one table that says which test a maker's property comes from, and
on what evidence. A property or source that is not in it is not compared.
Classes are compared only within one test, in the order the test defines;
nothing is converted from one test to another. 1 is the best class in all of
them (0 in SCHOTT's stain test).

A mirror of unknown date and the 2019 NIKON/HIKARI file are not in USES:
their makers do not say, or no longer say, how those classes were measured.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from glassmatch.grades import Grade

ATTACKS = {"acid": "acid resistance", "alkali": "alkali resistance",
           "climate": "climate/water resistance", "stain": "stain resistance"}


@dataclass(frozen=True)
class Method:
    attack: str
    classes: tuple              # best first
    test: str                   # what is done
    digit: bool = False         # a second digit for the look of the surface


def _to(n: int, first: int = 1) -> tuple:
    return tuple(range(first, n + 1))


# ISO 8424 goes on from 5 (pH 0.3) to 51-53 (pH 4.6): next to each other. The
# second digit of the ISO tests, .0-.4, is the visible change of the surface,
# from none to a thick loose layer.
METHODS: dict[str, Method] = {
    "ISO 8424": Method("acid", (1, 2, 3, 4, 5, 51, 52, 53),
                       "SR: time to dissolve 0.1 um in acid, pH 0.3 or 4.6, 25 C",
                       True),
    "JOGIS 06 acid": Method("acid", _to(6), "powder: loss of mass in boiling "
                                            "0.01 N nitric acid, 60 min"),
    "GB/T 17129 acid": Method("acid", _to(6), "CDGM DA, powder: loss of mass"),
    "HIKARI AR(S)": Method("acid", _to(7), "surface: time to an amber film in "
                                           "buffers of pH 4.6, 5.9, 6.8, 30 C"),
    "ISO 10629": Method("alkali", _to(4), "AR: time to dissolve 0.1 um in sodium "
                                          "hydroxide, 50 C", True),
    "ISO 9689": Method("alkali", _to(4), "PR: time to dissolve 0.1 um in sodium "
                                         "tripolyphosphate (detergent), 50 C", True),
    "ISO/WD 13384": Method("climate", _to(4), "SCHOTT CR: haze after 30 h of "
                                              "40/50 C cycles in saturated vapour"),
    "CDGM CR": Method("climate", _to(4), "haze after 15 cycles of 40/50 C at 90 % "
                                         "relative humidity"),
    "OHARA W(S)": Method("climate", _to(4), "surface seen after 24 h (6 h) at 50 C, "
                                            "85 % humidity"),
    "JOGIS 07": Method("climate", _to(5), "surface: haze after 48 h of cycles in "
                                          "humid heat"),
    "JOGIS 06 water": Method("climate", _to(6), "powder: loss of mass in boiling "
                                                "water, 60 min"),
    "GB/T 17129 water": Method("climate", _to(6), "CDGM DW, powder: loss of mass"),
    "SCHOTT FR": Method("stain", _to(5, 0), "time to a stain under acetate "
                                            "solutions of pH 4.6 or 5.6"),
    "HOYA T_blue": Method("stain", _to(5), "time to a blue film in pure water, 50 C"),
}

# Where the makers publish their methods (read 2026-12-25).
SOURCES = {
    "SCHOTT-TIE-30": "https://media.schott.com/api/public/content/"
                     "58dbffc483684606911cbe9c34eab9c5 (TIE-30, February 2024)",
    "SCHOTT-SHEET": "SCHOTT optical glass overview workbook, 2025-11-13, sheet "
                    "Description: standards of CR, SR, AR, PR; WR-J and SR-J "
                    "'according JOGIS'",
    "OHARA-WEB": "https://oharacorp.com/optical-glass/chemical-properties/ "
                 "(sections 4.1-4.3)",
    "HIKARI-CATALOG": "https://www.nikon.com/business/components/lineup/materials/"
                      "optical-glass/assets/pdf/hikari_catalog2023.pdf "
                      "(sections 4.1-4.5)",
    "HOYA-CATALOG": "HOYA Optical Glass catalog, sections 3.1-3.2, read in the copy "
                    "at https://wp.optics.arizona.edu/optomech/wp-content/uploads/"
                    "sites/53/2016/10/Hoya-OpticalGlass.pdf",
    "CDGM-SHEET": "CDGM202609.pdf (cdgmgd.com), sections 3.3-3.5",
    "SUMITA-DATABOOK": "https://www.sumita-opt.co.jp/download_files/ja/data/"
                       "glassdatabook_ver14.01.00.pdf (sections 5.2-5.3)",
}


@dataclass(frozen=True)
class Use:
    maker: str
    prop: str                   # in properties.csv
    source_ids: tuple
    method: str                 # in METHODS
    evidence: str               # in SOURCES
    note: str = ""              # how the column was matched to the test
    digit: bool = True          # does the maker print the second digit?


_SCHOTT = ("SCHOTT-AGF-2025-06", "SCHOTT-XLSX-2025-11-13")
_OHARA = ("OHARA-XLSX-2026-04-02", "OHARA-L-XLSX-2025-03-12",
          "OHARA-SPECIAL-XLSX-2025-03-12")
_HIKARI = ("HIKARI-XLSX-2025-06-01",)
_SAME_06 = ("The published procedure and class limits are those HIKARI states for "
            "JOGIS 06-1999.")

USES = (
    Use("SCHOTT", "climate_resistance", _SCHOTT, "ISO/WD 13384", "SCHOTT-TIE-30",
        "The .agf field equals the workbook's CR for all 150 glasses."),
    Use("SCHOTT", "stain_resistance", _SCHOTT, "SCHOTT FR", "SCHOTT-TIE-30",
        "Equals FR for all 154."),
    Use("SCHOTT", "acid_resistance", _SCHOTT, "ISO 8424", "SCHOTT-TIE-30",
        "Equals SR for all 154."),
    Use("SCHOTT", "alkali_resistance", _SCHOTT, "ISO 10629", "SCHOTT-TIE-30",
        "Equals AR for all 154."),
    Use("SCHOTT", "phosphate_resistance", _SCHOTT, "ISO 9689", "SCHOTT-TIE-30",
        "Equals PR for all 152."),
    Use("SCHOTT", "water_resistance_powder", _SCHOTT[1:], "JOGIS 06 water",
        "SCHOTT-SHEET", "SCHOTT names JOGIS, not its number."),
    Use("SCHOTT", "acid_resistance_powder", _SCHOTT[1:], "JOGIS 06 acid",
        "SCHOTT-SHEET", "SCHOTT names JOGIS, not its number."),
    Use("OHARA", "acid_resistance", ("OHARA-AGF-2026-05-29",), "ISO 8424",
        "OHARA-WEB", "Equals the workbook's SR for all 95 compared."),
    Use("OHARA", "phosphate_resistance", ("OHARA-AGF-2026-05-29",), "ISO 9689",
        "OHARA-WEB", "Equals PR for all 95 compared."),
    Use("OHARA", "climate_resistance", ("OHARA-AGF-2026-05-29",), "OHARA W(S)",
        "OHARA-WEB", "Equals W(S)max, the better end of a range, for all 95."),
    Use("OHARA", "weathering_resistance_surface_max", _OHARA, "OHARA W(S)",
        "OHARA-WEB"),
    Use("OHARA", "weathering_resistance_surface_min", _OHARA, "OHARA W(S)",
        "OHARA-WEB", "The worse end, where a range is given."),
    Use("OHARA", "water_resistance_powder", _OHARA, "JOGIS 06 water", "OHARA-WEB",
        _SAME_06),
    Use("OHARA", "acid_resistance_powder", _OHARA, "JOGIS 06 acid", "OHARA-WEB",
        _SAME_06),
    Use("HIKARI", "acid_resistance_surface", _HIKARI, "HIKARI AR(S)",
        "HIKARI-CATALOG"),
    Use("HIKARI", "phosphate_resistance", _HIKARI, "ISO 9689", "HIKARI-CATALOG",
        "Printed without the second digit.", digit=False),
    Use("HIKARI", "climate_resistance", _HIKARI, "JOGIS 07", "HIKARI-CATALOG"),
    Use("HIKARI", "water_resistance_powder", _HIKARI, "JOGIS 06 water",
        "HIKARI-CATALOG"),
    Use("HIKARI", "acid_resistance_powder", _HIKARI, "JOGIS 06 acid",
        "HIKARI-CATALOG"),
    Use("HOYA", "climate_resistance", ("HOYA-AGF-2026-07-07",), "JOGIS 06 water",
        "HOYA-CATALOG", "The .agf field is the workbook's DW for all 238 glasses, "
                        "not its climate class DH."),
    Use("HOYA", "water_resistance_powder", ("HOYA-XLSX-2026-04-01-MIRROR",),
        "JOGIS 06 water", "HOYA-CATALOG"),
    Use("HOYA", "acid_resistance", ("HOYA-AGF-2026-07-07",), "JOGIS 06 acid",
        "HOYA-CATALOG", "The workbook's DA for all 238."),
    Use("HOYA", "stain_resistance", ("HOYA-AGF-2026-07-07",), "HOYA T_blue",
        "HOYA-CATALOG", "The workbook's Tblue for all 223."),
    # The limits of DA are those of JOGIS 06, those of DW are not (class 1 ends
    # at 0.04 %, not 0.05 %), and CDGM names the Chinese standard for both.
    Use("CDGM", "water_resistance_powder", ("CDGM-XLSX-2026-09",),
        "GB/T 17129 water", "CDGM-SHEET"),
    Use("CDGM", "acid_resistance_powder", ("CDGM-XLSX-2026-09",),
        "GB/T 17129 acid", "CDGM-SHEET"),
    # Reads like SCHOTT's test, with the same limits, but CDGM gives 90 %
    # humidity where SCHOTT has saturated vapour, and names no standard.
    Use("CDGM", "climate_resistance", ("CDGM-AGF-2026-09",), "CDGM CR", "CDGM-SHEET",
        "The .agf field equals the workbook's CR for all 164."),
    Use("SUMITA", "climate_resistance", ("SUMITA-AGF-2026-08-26",), "JOGIS 07",
        "SUMITA-DATABOOK", "Equals the data book's DW (surface) for all 121."),
    Use("SUMITA", "acid_resistance", ("SUMITA-AGF-2026-08-26",), "JOGIS 06 acid",
        "SUMITA-DATABOOK", "Equals the data book's RA for 123 of 124 (K-SK5 "
                           "differs). " + _SAME_06),
)


def _place(method: Method, value):
    """(rank, second digit) of a class, or None when the test has no such one."""
    try:
        tenths = float(value) * 10
    except (TypeError, ValueError):
        return None
    if not math.isfinite(tenths) or tenths < 0 or abs(tenths - round(tenths)) > 1e-6:
        return None
    number, digit = divmod(round(tenths), 10)
    if number not in method.classes or digit > (4 if method.digit else 0):
        return None
    return method.classes.index(number), digit


def grade(method: str, value, upto=None, digit: bool = True) -> Grade | None:
    """A class as printed, or a range of them (upto: its other end); None when
    it is not a class of the test. digit False: the maker prints none."""
    m = METHODS[method]
    ends = [(p, v) for v in (value, value if upto is None else upto)
            if (p := _place(m, v)) is not None]
    if len(ends) < 2:
        return None
    (low, first), (high, last) = sorted(ends, key=lambda e: e[0])
    text = f"{float(first):g}"
    if low[0] != high[0]:
        return Grade(low[0], f"{text}-{float(last):g}", last=high[0])
    return Grade(low[0], text, change=low[1] if m.digit and digit else None)


def grades(db) -> dict:
    """{glass_id: {attack: {method: Grade}}} for everything that can be
    compared. Two classes of one glass in one test are a range."""
    uses = {(s, u.prop): u for u in USES for s in u.source_ids}
    p = db.properties
    p = p[p["property"].isin({u.prop for u in USES})]
    found = {}
    for gid, prop, source, value in zip(p["glass_id"], p["property"],
                                        p["source_id"], p["value"]):
        use = uses.get((source, prop))
        if use is not None and _place(METHODS[use.method], value) is not None:
            found.setdefault((str(gid), use.method), []).append((value, use.digit))
    out = {}
    for (gid, method), got in found.items():
        m = METHODS[method]
        values = sorted((v for v, _ in got), key=lambda v: _place(m, v))
        out.setdefault(gid, {}).setdefault(m.attack, {})[method] = grade(
            method, values[0], values[-1], all(d for _, d in got))
    return out


def why_unknown(a: dict, b: dict) -> str:
    """Why two materials' grades for one attack say nothing about each other."""
    if not a or not b:
        return "no class by a known test"
    if set(a) & set(b):
        return "a range of classes"
    return f"tests differ: {' and '.join(a)} / {' and '.join(b)}"
