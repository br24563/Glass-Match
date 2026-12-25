"""Chalcogenide glasses from the makers' own data sheets.

One parser per layout: SCHOTT's IRG sheets, Vitron's IG sheets, Amorphous
Materials' AMTIR sheets, LightPath's BD-2 and BD6 sheets and the "IR GLASS"
sheet of NHG's data workbook. Each takes the text (or rows) of a file and
returns one record per glass:

  composition  as printed, or None
  properties   {stored property: (value, unit, note)}; the note holds the
               maker's own term and the temperature range it states
  index        [(wavelength_um, n)] as tabulated
  fit          {"formula": Zemax formula number, "coefficients": [...]} or None
  dn_dt        [(wavelength_um, t_lo_c, t_hi_c, basis, 1e-6/K)]; t_lo = t_hi
               for a value stated at one temperature, both None and basis
               "not stated" where the sheet gives none
  remark       what the sheet states that cannot be stored as a value

A value that is not printed is absent; nothing is converted but units.
"""
from __future__ import annotations

import re

from glassmatch.spectra import zemax_n

FIT_TOL = 2e-4              # four printed decimals + fit residual
READ_TOL = 1e-3             # the makers' own index tolerance
NOT_STATED = "not stated"


def record(**kw) -> dict:
    return {"composition": None, "properties": {}, "index": [], "fit": None,
            "dn_dt": [], "remark": "", **kw}


def check_fit(fit: dict, index) -> tuple:
    """(whether the fit gives every tabulated value, the largest difference)."""
    c = list(fit["coefficients"])
    worst = max(abs(zemax_n(fit["formula"], c, w) - n) for w, n in index)
    return len(index) >= 5 and worst <= FIT_TOL, worst


def reproduced(fit: dict, index) -> list:
    """The table entries over which the fit holds: from the longest wavelength
    down to the first entry it misses by more than FIT_TOL; [] when that is
    fewer than five."""
    c, held = fit["coefficients"], []
    for w, n in sorted(index, reverse=True):
        if abs(zemax_n(fit["formula"], c, w) - n) > FIT_TOL:
            break
        held.insert(0, (w, n))
    return held if len(held) >= 5 else []


def contradicted(fit: dict, index) -> list:
    """The one table entry the maker's own formula contradicts (by more than
    READ_TOL) when it gives every other entry within FIT_TOL; else []."""
    c = fit["coefficients"]
    off = {(w, n): abs(zemax_n(fit["formula"], c, w) - n) for w, n in index}
    bad = [e for e, d in off.items() if d > READ_TOL]
    rest = [d for d in off.values() if d <= READ_TOL]
    return bad if len(bad) == 1 and max(rest, default=1) <= FIT_TOL else []


def readable_part(index) -> list:
    """The long-wavelength end of an index table over which reading between
    two entries on a straight line errs by less than READ_TOL. The curve is
    steep towards the visible, where these tables are too coarse for that.
    The error is judged by leaving out one entry: a quarter of what a step
    twice as long gives."""
    pts = sorted(index)
    start = len(pts) - 1
    for i in range(len(pts) - 3, -1, -1):
        (a, na), (b, nb), (c, nc) = pts[i:i + 3]
        line = na + (nc - na) * (b - a) / (c - a)
        if abs(line - nb) / 4 > READ_TOL:
            break
        start = i
    return pts[start:]


def _num(text: str) -> float:
    return float(re.sub(r"\s", "", text).replace("–", "-").replace("−", "-"))


def _first(pattern: str, text: str):
    m = re.search(pattern, text)
    return _num(m.group(1)) if m else None


def _properties(text: str, table) -> dict:
    """{property: (value, unit, note)} for the (property, pattern, factor,
    unit, note) rows whose pattern is in the text."""
    out = {}
    for name, pattern, factor, unit, note in table:
        v = _first(pattern, text)
        if v is not None:
            out[name] = (round(v * factor, 6), unit, note)
    return out


NUM = r"(\d+(?:\.\d+)?)"
CTE_NOTE = "CTE, stated for {} C (not -30/+70 C)."


# --- SCHOTT ------------------------------------------------------------------

def schott(text: str) -> dict:
    """The property block of an IRG data sheet."""
    m = re.search(r"Compos\w+ ?(?!Density)(\w+)", text)
    lo_hi = re.search(r"Thermal Expansion \((\d+) – (\d+) *°C\)", text)
    cte = CTE_NOTE.format(f"{lo_hi[1]} ... {lo_hi[2]}") if lo_hi else ""
    return record(composition=m and m[1], properties=_properties(text, [
        ("density", rf"Density {NUM} g/cm3", 1, "g/cm3", "Density."),
        ("cte", rf"Thermal Expansion \([^)]*\) {NUM} +· +10–6/K", 1, "1e-6/K", cte),
        ("specific_heat", rf"Specific Heat {NUM} J/\(g · K\)", 1, "J/(g K)", "Specific heat."),
        ("thermal_conductivity", rf"Thermal Conductivity(?: \([^)]*\))? {NUM} W/\(m · K\)", 1,
         "W/(m K)", "Thermal conductivity."),
        ("tg", rf"ransition Temperature {NUM}\s*°C", 1, "C",
         "'Transition Temperature'; method not stated."),
        ("knoop_hardness", rf"Hardness \(Knoop\) {NUM} GPa", 100, "1e7 Pa",
         "Knoop hardness, printed in GPa; load not stated."),
        ("shear_modulus", rf"Shear Modulus {NUM} GPa", 1, "GPa", "Shear modulus."),
        ("youngs_modulus", rf"Young’s Modulus {NUM} GPa", 1, "GPa", "Young's modulus."),
    ]))


def cdgm_expansion(rows) -> dict:
    """{glass name: CTE over 20 ... 120 C in 1e-6/K} from the "infrared glass"
    sheet of CDGM's data workbook, whose column is in 1e-7/K."""
    head = [re.sub(r"\s", "", str(c or "")) for c in rows[0]]
    j = next(i for i, h in enumerate(head) if re.search(r"α20/120℃.*10-7/K", h))
    return {str(r[0]).strip(): round(r[j] / 10, 4) for r in rows[1:]
            if r[0] and isinstance(r[j], (int, float))}


# --- Vitron ------------------------------------------------------------------

def vitron(text: str) -> dict:
    """An IG data sheet. Its text comes with blanks inside the numbers, so
    they are taken out first and every number is found by its fixed number
    of decimals or by its unit."""
    t = re.sub(r"\s", "", text)
    table = t.split("n(λ)", 1)[1].split("Sellmeier", 1)[0]
    index = [(float(w), float(n)) for w, n in
             re.findall(r"(\d{1,2}\.\d\d)(-|\d\.\d{4})", table) if n != "-"]
    a, b1, c1, b2, c2 = (float(x) for x in re.search(
        r"A(\d+\.\d{4})B1(\d+\.\d{4})C1(\d+\.\d{4})B2(\d+\.\d{4})C2(\d+\.\d{4})", t).groups())
    row = re.search(r"λTK\d\.\d\d∙10-1(3\.4)(\d+\.\d)∙10-6"
                    r"D0\d\.\d\d∙10-5(7\.0)(\d+\.\d)∙10-6"
                    r"E0\d\.\d\d∙10-5(10\.6)(\d+\.\d)∙10-6", t).groups()
    note = "Oct 2020 sheet: typical value."
    prelim = " Marked preliminary." if "*Preliminary" in t else ""
    cte = CTE_NOTE.format("20 ... 100")
    comp = re.search(r"Composition(.+?)Density", t)
    return record(
        composition=comp and comp[1], index=index,
        # The sheet prints n^2 = A + B1 L^2/(L^2 - C1^2) + B2 L^2/(L^2 - C2^2).
        fit={"formula": 2, "coefficients": [round(a - 1, 4), 0.0, b1, c1 * c1, b2, c2 * c2]},
        dn_dt=[(float(row[i]), 20.0, 20.0, "absolute", float(row[i + 1])) for i in (0, 2, 4)],
        properties=_properties(t, [
            ("density", rf"Density{NUM}g∙cm-3", 1, "g/cm3", "Density." + prelim),
            ("cte", rf"ThermalExpansion\(20°C–100°C\){NUM}x10-6K-1", 1, "1e-6/K", cte + prelim),
            ("specific_heat", rf"SpecificHeatCapacity{NUM}J", 1, "J/(g K)",
             "Specific heat." + prelim),
            ("thermal_conductivity", rf"ThermalConductivity{NUM}W", 1, "W/(m K)",
             "Thermal conductivity." + prelim),
            ("tg", rf"TransitionTemperature{NUM}°C", 1, "C",
             "'Transition Temperature'; method not stated." + prelim),
            ("youngs_modulus", rf"Young’sModulus{NUM}GPa", 1, "GPa", "Young's modulus." + prelim),
            ("shear_modulus", rf"ShearModulus{NUM}GPa", 1, "GPa", "Shear modulus." + prelim),
            ("knoop_hardness", rf"Hardness\(Knoop\){NUM}GPa", 100, "1e7 Pa",
             "Knoop hardness, printed in GPa; load not stated." + prelim)]),
        remark=note)


# --- Amorphous Materials -----------------------------------------------------

def ami(text: str) -> dict:
    """An AMTIR data sheet: index at 20 C and the average dn/dT beside it,
    for which the sheet states neither temperatures nor absolute/relative."""
    rows = re.findall(r"^(\d{1,2}\.0000|1\.5000) (\d\.\d{5}) (0\.0000\d\d|0\.0001\d\d)$",
                      text, re.M)
    coeffs = re.search(r"^1 ((?:\d+\.\d+ ?){6})$", text, re.M)
    at10 = next((float(d) * 1e6 for w, _, d in rows if float(w) == 10.0), None)
    props = _properties(text, [
        ("density", rf"Density {NUM} gm/cm", 1, "g/cm3", "Density."),
        ("tg", rf"Glass Transition Temperature \(Tg\) {NUM} oC", 1, "C",
         "'Glass Transition Temperature'; from the dilatometer curve."),
        ("specific_heat", rf"Specific Heat {NUM} J/gm-K", 1, "J/(g K)", "Specific heat."),
        ("thermal_conductivity", rf"Thermal Conductivity {NUM} W/m-K", 1, "W/(m K)",
         "Thermal conductivity."),
        ("youngs_modulus", rf"Young’s Modulus \(E\) {NUM} GPa", 1, "GPa", "Young's modulus."),
        ("shear_modulus", rf"Shear Modulus \(G\) {NUM} GPa", 1, "GPa", "Shear modulus."),
        # The range nearest to -30/+70 C that the sheet prints.
        ("cte", rf"Thermal Expan\. Coeff\. +\(25 to 100 °C\) {NUM} ppm / oC", 1, "1e-6/K",
         CTE_NOTE.format("25 ... 100")),
        ("cte", rf"\(25 to 150 C\) = {NUM} ppm / oC", 1, "1e-6/K",
         CTE_NOTE.format("25 ... 150"))])
    return record(
        composition=next(iter(re.findall(r"^(?:GeAsSe|AsSe)$", text, re.M)), None),
        index=[(float(w), float(n)) for w, n, _ in rows],
        fit=coeffs and {"formula": 2, "coefficients": [float(x) for x in coeffs[1].split()]},
        dn_dt=[(float(w), None, None, NOT_STATED, round(float(d) * 1e6, 1))
               for w, _, d in rows],
        properties=props,
        remark="" if at10 is None else
        f"The sheet's average dn/dT ({at10:.0f}e-6/K at 10 um) is not used: whether it is "
        "absolute or relative to air is not stated (AMI's notes for OpticStudio give "
        "20 ... 80 C as its temperatures).")


def ami_measured(text: str) -> list:
    """[(wavelength_um, n)] as measured, from the table with which AMI's notes
    for optical design programs compare the fit; at the fit's temperature."""
    return [(float(w), float(n)) for w, n in
            re.findall(r"^(\d{1,2}\.\d{4}) (\d\.\d{5}) \d\.\d{5} -?0\.\d+$", text, re.M)]


# --- LightPath ---------------------------------------------------------------

def lightpath_bd2(text: str) -> dict:
    d = _first(rf"dn/dT {NUM} x 10-6 / °C", text)
    return record(
        composition="Ge28Sb12Se60" if re.search(r"\(Ge\) 28%.*\(Sb\) 12%.*\(Se\) 60%",
                                                text, re.S) else None,
        index=[(float(w), float(n)) for w, n in
               re.findall(r"^(\d{1,2}) (2\.\d{4}) \d\.\d\d$", text, re.M)],
        properties=_properties(text, [
            ("density", rf"Density {NUM} g/cm", 1, "g/cm3", "Density, after molding."),
            ("knoop_hardness", rf"Hardness {NUM} knoop", 1, "HK",
             "Knoop hardness, after molding; load not stated."),
            ("youngs_modulus", rf"Modulus {NUM} GPa", 1, "GPa", "Young's modulus."),
            ("tg", rf"Tg {NUM} °C", 1, "C", "'Tg'; method not stated."),
            ("cte", rf"CTE {NUM} x 10-6 / °C", 1, "1e-6/K", "CTE; temperature range not stated.")]),
        remark="" if d is None else
        f"The sheet's dn/dT ({d:g}e-6/K) is not used: no wavelength, temperature or basis "
        "is stated.")


def lightpath_bd6(text: str) -> dict:
    """The index table only: the sheet's property table is set in a font
    whose text layer holds other characters, so it cannot be parsed."""
    tail = text.split("Wavelength (um)")[1].split("Refractive index")[0].split()
    half = len(tail) // 2
    return record(
        composition=(re.search(r"\((As40Se60)\)", text) or [None, None])[1],
        index=list(zip(map(float, tail[:half]), map(float, tail[half:]), strict=True)),
        remark="The sheet's density, Tg, CTE and dn/dT can only be read from the page "
               "image and are not stored.")


# --- NHG ---------------------------------------------------------------------

def nhg(rows) -> dict:
    """{glass name: record} from the rows of the "IR GLASS" sheet; columns by
    their two header rows. Only the IRG2xx types are chalcogenides."""
    top, sub = rows[0], rows[1]
    heads, group = {}, ""
    for j, cell in enumerate(sub):
        group = str(top[j]) if j < len(top) and top[j] else group
        name = str(cell if cell else top[j] or "").strip()
        heads[j] = (re.sub(r"\s+", " ", group), re.sub(r"\s", "", name))
    span = re.compile(r"\((-?\d+)～(\d+)\)℃ +Relative value dn/dt")
    out = {}
    for r in rows[2:]:
        name = str(r[1] or "")
        if not re.fullmatch(r"IRG2\d\d", name):
            continue
        s, coeffs = record(), []
        ctes = {}
        for j, (g, h) in heads.items():
            v = r[j] if j < len(r) else None
            if j == 2 and isinstance(v, str) and not v.startswith("#"):
                s["composition"] = v
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                continue
            m = re.fullmatch(r"n(\d+(?:\.\d+)?)", h)
            wl = re.match(r"(\d+(?:\.\d+)?)μm", h)
            if g.startswith("Mean Dispersion") and m:
                s["index"].append((float(m[1]), float(v)))
            elif g.startswith("Dispersion Formula") and h in "ABCDEF":
                coeffs.append(float(v))
            elif span.match(g) and wl:
                lo, hi = (float(x) for x in span.match(g).groups())
                s["dn_dt"].append((float(wl[1]), lo, hi, "relative", float(v)))
            elif g.startswith("Internal Transmittance") and "τ2mm" in g and wl:
                s.setdefault("transmission_2mm", []).append((float(wl[1]), float(v)))
            elif re.fullmatch(r"α-?\d+/\d+℃\(10-7/K\)", h):
                ctes[re.search(r"α(-?\d+)/(\d+)", h).groups()] = v / 10
            for prop, head, factor, unit, note in (
                    ("tg", "Tg(℃)", 1, "C", "'Tg'; method not stated."),
                    ("yield_point", "Ts(℃)", 1, "C", "Sag temperature Ts."),
                    ("knoop_hardness", "HK(107Pa)", 1, "1e7 Pa", "Knoop hardness HK."),
                    ("youngs_modulus", "E(GPa)", 1, "GPa", "Young's modulus."),
                    ("shear_modulus", "G(GPa)", 1, "GPa", "Shear modulus."),
                    ("poisson_ratio", "μ", 1, "", "Poisson's ratio."),
                    ("specific_heat", "Cp(J/gK)", 1, "J/(g K)", "Specific heat."),
                    ("density", "ρ(g/cm3)", 1, "g/cm3", "Density.")):
                if h == head:
                    s["properties"][prop] = (round(v * factor, 6), unit, note)
        for rng in (("-60", "120"), ("20", "120")):     # encloses -30/+70 first
            if rng in ctes:
                s["properties"]["cte"] = (round(ctes[rng], 4), "1e-6/K",
                                          CTE_NOTE.format(" ... ".join(rng)))
                break
        if len(coeffs) == 6:
            s["fit"] = {"formula": 3, "coefficients": coeffs}
        for key in ("index", "dn_dt"):
            s[key].sort()
        out[name] = s
    return out
