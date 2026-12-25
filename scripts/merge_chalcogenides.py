"""Import the makers' data sheets of chalcogenide glasses.

    python scripts/merge_chalcogenides.py [--staging DIR]

Reads the files staged under data/staging/official (never committed) with
glassmatch/importers/chalcogenides.py and writes:

  SCHOTT IRG 22-27   properties, dn/dT at 22 C, index table of IRG 26
                     (whose .agf fit fails the check against that table)
  CDGM HWS           CTE 20/120 C where the .agf gives none
  Vitron, NHG, Amorphous Materials, LightPath
                     whole glasses under the maker's own id; entries of the
                     third-party mirrors are not touched

A dispersion fit is stored only over the wavelengths where it gives the
maker's own index table; the table is stored instead when it does not. Re-running replaces this script's
rows and nothing else. Run after merge_agf.py and merge_dndt.py; rebuilds
MANIFEST.json.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import warnings
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from glassmatch import crossref  # noqa: E402
from glassmatch.importers import chalcogenides as ch  # noqa: E402

NORM = ROOT / "data" / "normalized"
SHEETS = ROOT / "data" / "validation" / "schott_irg_datasheets.csv"
ACCESSED = "2026-12-25"
LICENSE = ("redistribution-limited; data sheet stays local, only normalized "
           "rows committed")
NO_TERMS = "No terms of reuse are stated on the site or in the file (read 2026-12-25)."
SCHOTT_TERMS = ("SCHOTT's disclaimer (read 2026-12-25): content may not be copied or "
                "disseminated for commercial purposes without prior written permission.")
SCHOTT_URL = ("https://www.schott.com/en-gb/products/"
              "infrared-glasses-and-materials-p1000261/downloads")
VITRON_URL = "https://www.vitron.de/ir-glaeser/technische-daten"
AMI_URL = "https://www.amorphousmaterials.com/products/"
LP_URL = "https://www.lightpath.com/glass-material-datasheets"
NHG_URL = "http://www.hbnhg.com/AllKindsOfDownloads/index.aspx"

SCHOTT = "SCHOTT-IRG-DATASHEETS-2018"
CDGM, VITRON = "CDGM-XLSX-2026-09", "VITRON-IG-DATASHEETS-2020-10"
AMI1, AMI8 = "AMI-AMTIR-1-DATASHEET-2024-11", "AMI-AMTIR-8-DATASHEET-2024-10"
BD2, BD6, NHG = ("LIGHTPATH-BD-2-DATASHEET", "LIGHTPATH-BD6-DATASHEET",
                 "NHG-XLSX-2026-08")
SOURCES = [
    (SCHOTT, "SCHOTT", "SCHOTT IRG data sheets, 2018", SCHOTT_URL,
     "irg22/24/25/26/27.pdf", "2018",
     "n and absolute dn/dT at 22 C, thermal and mechanical properties. IRG 27: the printed "
     "index at 10 um (2.3842) is not used; the constants on the same sheet give 2.3873 "
     f"there and every other entry to 0.00005. {SCHOTT_TERMS}"),
    (VITRON, "VITRON", "Vitron IG data sheets, October 2020", VITRON_URL,
     "vitron-ig-N-datenblatt-okt-2020-1.pdf", "2020-10",
     f"IG2, IG3, IG4, IG5, IG6, IG9 (IG9 marked preliminary). {NO_TERMS}"),
    (AMI1, "AMI", "AMTIR-1 data sheet and design-program notes, November 2024", AMI_URL,
     "AMTIR-1-Datasheet-2024-11-21.pdf; AMTIR-1-Zemax-notes-2024.pdf", "2024-11-21", NO_TERMS),
    (AMI8, "AMI", "AMTIR-8 data sheet, October 2024", AMI_URL, "AMTIR-8-Datasheet.pdf",
     "2024-10-07", NO_TERMS),
    (BD2, "LIGHTPATH", "LightPath BD-2 data sheet, Rev 5/13", LP_URL, "BD-2.pdf", "2013-05",
     f"Values after molding. {NO_TERMS}"),
    (BD6, "LIGHTPATH", "LightPath BD6 data sheet", LP_URL, "BD-6.pdf", "", NO_TERMS),
    (NHG, "NHG", "NHG product data workbook, 2026-08-26", NHG_URL,
     "NHG_data_book_20260826.xlsx", "2026-08-26",
     "Sheet 'IR GLASS'. The first dn/dT column is headed '3 um / 3.39 um' without saying "
     f"which applies; it is stored at 3 um. {NO_TERMS}"),
]
MAKERS = [
    ("AMI", "Amorphous Materials, Inc.", "https://www.amorphousmaterials.com",
     "AMTIR glasses from the maker's own data sheets."),
    ("LIGHTPATH", "LightPath Technologies", "https://www.lightpath.com",
     "BD-2 and BD6 from the maker's data sheets; every other entry is a third-party "
     "mirror via nzhagen/zemaxglass, vintage unknown."),
    ("NHG", "NHG (Hubei Xinhuaguang Information Materials)", "http://www.hbnhg.com",
     "Infrared glasses IRG201-IRG209 from the maker's data workbook."),
    ("VITRON", "VITRON Spezialwerkstoffe GmbH", "https://www.vitron.de",
     "IG glasses from the maker's own data sheets."),
]
POINTS = ["glass_id", "wavelength_um", "temperature_c", "basis", "dn_dt", "unit",
          "source_id"]
TABLES = ("glasses", "properties", "sellmeier", "spectral_nk", "transmission",
          "sources", "manufacturers", "equivalents", "dn_dt_measured")


def pdf(path: Path) -> str:
    from pypdf import PdfReader
    return "\n".join(p.extract_text() or "" for p in PdfReader(path).pages)


def sheet(path: Path, name: str) -> list:
    import openpyxl
    warnings.filterwarnings("ignore", module="openpyxl")
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = next(w for w in wb if w.title.strip().lower() == name)
    return [list(r) for r in ws.iter_rows(values_only=True)]


def new_glasses(st: Path):
    """(maker, name, source, record, table the fit is checked against, status
    remark) of every glass that gets its own entry."""
    for i in (2, 3, 4, 5, 6, 9):
        s = ch.vitron(pdf(st / "vitron" / f"vitron-ig-{i}-datenblatt-okt-2020-1.pdf"))
        yield ("VITRON", f"IG{i}", VITRON, s, s["index"],
               "Listed by Vitron among the types it currently produces.")
    d = st / "amorphous_materials"
    s = ch.ami(pdf(d / "AMTIR-1-Datasheet-2024-11-21.pdf"))
    notes = pdf(d / "AMTIR-1-Zemax-notes-2024.pdf")
    # The sheet's table is at 20 C, its fit at 22 C.
    yield ("AMI", "AMTIR-1", AMI1, s, ch.ami_measured(notes),
           "On the maker's product page. Index: fit at 22 C.")
    s = ch.ami(pdf(d / "AMTIR-8-Datasheet.pdf"))
    yield ("AMI", "AMTIR-8", AMI8, s, s["index"],
           "On the maker's product page. AMI states that it may be used as a direct "
           "replacement for Schott IRG-25, though of a completely different chemical family.")
    yield ("LIGHTPATH", "BD-2", BD2, ch.lightpath_bd2(pdf(st / "lightpath" / "BD-2.pdf")),
           None, "On the maker's data sheet page. Index after molding.")
    yield ("LIGHTPATH", "BD6", BD6, ch.lightpath_bd6(pdf(st / "lightpath" / "BD-6.pdf")),
           None, "On the maker's data sheet page. Index +/-0.001.")
    rows = sheet(st / "nhg" / "NHG_data_book_20260826.xlsx", "ir glass")
    freq = next(j for j, c in enumerate(rows[0]) if str(c).strip() == "Melting Frequency")
    said = {str(r[1]): r[freq] for r in rows[2:]}
    for name, s in ch.nhg(rows).items():
        yield ("NHG", name, NHG, s, s["index"],
               f"In the maker's current data workbook; melting frequency printed as "
               f"{said[name]}, not explained there.")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--staging", type=Path, default=ROOT / "data" / "staging" / "official")
    st = ap.parse_args().staging
    t = {n: pd.read_csv(NORM / f"{n}.csv", dtype=str, keep_default_na=False) for n in TABLES}
    order = {n: list(f.columns) for n, f in t.items()}
    add = {n: [] for n in t}
    points = []
    own = {s[0] for s in SOURCES}

    def properties(gid, sid, props):
        for name, (value, unit, note) in props.items():
            add["properties"].append(dict(
                glass_id=gid, property=name, value=f"{float(value):g}", unit=unit,
                data_type="manufacturer", source_id=sid, notes=note))

    def table(gid, sid, index):
        kept = ch.readable_part(index)
        for w, n in kept:
            add["spectral_nk"].append(dict(
                glass_id=gid, wavelength_um=f"{w:g}", n=f"{n:g}",
                data_type="manufacturer (tabulated n)", source_id=sid))
        print(f"  {gid}: index table {kept[0][0]:g}-{kept[-1][0]:g} um "
              f"({len(kept)} of {len(index)} entries)")

    # SCHOTT: the glasses exist; their sheets complete them.
    irg = pd.read_csv(SHEETS)
    schott_ids = []
    for num in (22, 24, 25, 26, 27):
        gid = f"SCHOTT-IRG{num}"
        schott_ids.append(gid)
        props = ch.schott(pdf(st / "schott_ir" / f"irg{num}.pdf"))["properties"]
        props.pop("density")                      # as in the .agf
        v, unit, note = props["cte"]
        if gid == "SCHOTT-IRG27":
            note += " SCHOTT's July 2018 .agf gives 21."
        props["cte"] = (v, unit, note)
        properties(gid, SCHOTT, props)
        mine = irg[irg["glass_id"] == gid]
        for r in mine.dropna(subset=["dn_dt_abs_1e6_per_k"]).itertuples():
            points.append((gid, r.wavelength_um, 22, "absolute", r.dn_dt_abs_1e6_per_k, SCHOTT))
        if num == 26:
            table(gid, SCHOTT, list(zip(mine["wavelength_um"], mine["n_22c"])))

    # CDGM: only where the .agf has no CTE.
    cdgm_mark = "CDGM data workbook: " + ch.CTE_NOTE.format("20 ... 120")
    p = t["properties"]
    t["properties"] = p = p[~((p["source_id"] == CDGM) & (p["notes"] == cdgm_mark))]
    for name, v in ch.cdgm_expansion(sheet(st / "cdgm" / "CDGM202609.xlsx",
                                           "infrared glass")).items():
        gid = f"CDGM-{name}"
        known = p[(p["glass_id"] == gid) & (p["property"] == "cte")]
        if known.empty and (t["glasses"]["glass_id"] == gid).any():
            properties(gid, CDGM, {"cte": (v, "1e-6/K", cdgm_mark)})
            print(f"  {gid}: CTE {v:g}")
        elif len(known):
            print(f"  {gid}: CTE 20/120 C {v:g} in the workbook, .agf value "
                  f"{known['value'].iloc[0]} kept")

    ids = []
    for maker, name, sid, s, check, remark in new_glasses(st):
        gid = f"{maker}-{name}"
        ids.append(gid)
        comp = f"Composition as printed: {s['composition']}. " if s["composition"] else ""
        add["glasses"].append(dict(
            glass_id=gid, manufacturer_id=maker, glass_name=name, manufacturer_code=name,
            glass_family="Optical glass", material_class="chalcogenide", status="standard",
            description=" ".join(f"Infrared glass. {comp}{remark} {s['remark']}".split())))
        properties(gid, sid, s["properties"])
        full = check
        check = ch.reproduced(s["fit"], check) if s["fit"] else []
        ok, worst = ch.check_fit(s["fit"], check or full) if s["fit"] else (False, None)
        if ok:
            c, f = s["fit"]["coefficients"], s["fit"]["formula"]
            lo, hi = check[0][0], check[-1][0]
            row = dict(glass_id=gid, wavelength_um=f"{lo:g}-{hi:g}", source_id=sid,
                       zemax_formula=str(f),
                       coefficients=" ".join(f"{x:.10g}" for x in c + [0.0] * (10 - len(c))),
                       formula="Herzberger (Zemax formula 3, maker's coefficients)")
            if f == 2:
                row["formula"] = "Sellmeier-1 (3-term, maker's coefficients)"
                row["n_terms"] = "3.0"
                for i in range(3):
                    row[f"B{i + 1}"] = f"{c[2 * i]:.10g}"
                    row[f"C{i + 1}_um2"] = f"{c[2 * i + 1]:.10g}"
            row["notes"] = (
                f"The maker's own coefficients. Maker table check: max |n - n_maker| = "
                f"{worst:.5f} at {len(check)} tabulated wavelengths {lo:g}-{hi:g} um "
                f"({sid}); tolerance {ch.FIT_TOL:g}. Valid over that span only"
                + ("." if len(check) == len(full) else
                   f"; it misses the table below {lo:g} um."))
            add["sellmeier"].append(row)
            print(f"  {gid}: fit {lo:g}-{hi:g} um, max difference {worst:.5f}")
        else:
            if worst is not None:
                print(f"  {gid}: the fit misses the maker's table by {worst:.5f}")
            table(gid, sid, s["index"])
        for wl, lo, hi, basis, v in s["dn_dt"]:
            if lo is None or lo == hi:
                points.append((gid, wl, "" if lo is None else lo, basis, v, sid))
            else:
                add["dn_dt_measured"].append(dict(
                    glass_id=gid, wavelength_um=str(wl), t_lo_c=f"{lo:g}", t_hi_c=f"{hi:g}",
                    basis=basis, dn_dt=str(v), unit="1e-6/K", reference_only="False",
                    source_id=sid))
        for wl, v in sorted(s.get("transmission_2mm", [])):
            add["transmission"].append(dict(
                glass_id=gid, wavelength_um=f"{wl:g}", transmission=f"{v:g}",
                thickness_mm="2.0", data_type="manufacturer", source_id=sid,
                notes="Internal transmittance at 2 mm, as printed."))

    add["equivalents"].append(dict(
        glass_id_a="LIGHTPATH-BD-2", glass_id_b="VITRON-IG5", source_id=BD2,
        relation=crossref.relation(crossref.SIMILAR, False),
        notes="The sheet lists under 'Equivalent Glasses': Amorphous Materials AMTIR-3; "
              "Schott/Vitron IG5."))
    for sid, maker, name, url, doc, date, note in SOURCES:
        add["sources"].append(dict(
            source_id=sid, manufacturer=maker, source_name=name, source_url=url,
            source_document=doc, publication_date=date, access_date=ACCESSED,
            license=LICENSE, notes=note))
    for mid, name, url, note in MAKERS:
        add["manufacturers"].append(dict(manufacturer_id=mid, name=name, website=url, notes=note))

    p = t["properties"]
    # SCHOTT's .agf repeats the 20/100 C figure in its -30/+70 C field.
    t["properties"] = p[~(p["glass_id"].isin(schott_ids) & (p["property"] == "cte"))]
    t["manufacturers"] = t["manufacturers"][
        ~t["manufacturers"]["manufacturer_id"].isin([m[0] for m in MAKERS])]
    t["glasses"] = t["glasses"][~t["glasses"]["glass_id"].isin(ids)]
    # The other two files are not kept sorted: new rows go to their end.
    unsorted = ("spectral_nk", "sources")
    keys = {"properties": ["glass_id", "property"],
            "manufacturers": ["manufacturer_id"],
            "equivalents": ["glass_id_a", "glass_id_b"]}
    for n, old in t.items():
        if "source_id" in old.columns:
            old = old[~old["source_id"].isin(own)]
        new = pd.concat([old, pd.DataFrame(add[n], columns=order[n])]).fillna("")
        if n not in unsorted:
            new = new.sort_values(keys.get(n, ["glass_id"]), kind="stable")
        new.to_csv(NORM / f"{n}.csv", index=False, lineterminator="\n")
        print(f"{n}: {len(add[n])} rows")
    pd.DataFrame([(g, f"{w:g}", t_c if t_c == "" else f"{t_c:g}", b, f"{v:g}", "1e-6/K", s)
                  for g, w, t_c, b, v, s in points], columns=POINTS).to_csv(
        NORM / "dn_dt_points.csv", index=False, lineterminator="\n")
    print(f"dn_dt_points: {len(points)} rows")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_data_manifest.py")],
                   check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
