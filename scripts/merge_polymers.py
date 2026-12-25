"""Import optical polymers.

    python scripts/merge_polymers.py [--staging DIR]

  Zeon        ZEONEX optical grade sheets staged under
              data/staging/official/zeon (never committed), read with
              glassmatch/importers/polymers.py: n_d, density, T_g and CTE.
              The sheets print no Abbe number and nothing is derived from n_d.
  Literature  measured PMMA, polystyrene, polycarbonate and Zeonex E48R pages
              of refractiveindex.info (CC0, committed under
              data/spectral/refractiveindex_info_polymers).

Entries of the third-party mirrors are not touched. Re-running replaces this
script's rows and nothing else; rebuilds MANIFEST.json.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from glassmatch.importers import polymers  # noqa: E402
from glassmatch.importers.refractiveindex_yaml import import_refractiveindex  # noqa: E402

NORM = ROOT / "data" / "normalized"
PAGES = ROOT / "data" / "spectral" / "refractiveindex_info_polymers"
ACCESSED = "2026-12-25"

ZEON = "ZEON-SMI-ZEONEX-SHEETS-2026-09"
ZEON_URL = "https://zeonsmi.com/resources/downloads/"
GRADES = ("K22R", "K26R", "T62R", "360R")
ZEON_SOURCE = dict(
    source_id=ZEON, manufacturer="ZEON",
    source_name="ZEONEX optical grade data sheets (Zeon Specialty Materials), V2026.09.29",
    source_url=ZEON_URL, source_document="ZEONEX_<grade>_V2026_09_29.pdf",
    publication_date="2026-09-29", access_date=ACCESSED,
    license=("redistribution-limited; data sheet stays local, only normalized "
             "rows committed"),
    notes=("K22R, K26R, T62R, 360R. Typical values, not specifications. No terms of "
           "reuse are stated on zeonsmi.com or in the sheets (read 2026-12-25). Zeon "
           "Corporation's own Japanese site forbids reuse without permission: nothing "
           "from it is stored."))
MAKER = dict(
    manufacturer_id="ZEON", name="Zeon Corporation", website="https://zeonsmi.com",
    notes=("ZEONEX optical grades K22R, K26R, T62R and 360R from Zeon Specialty "
           "Materials' data sheets; every other entry is a third-party mirror via "
           "nzhagen/zemaxglass, vintage unknown."))

# directory under PAGES -> (glass_id stem, display name, class)
LITERATURE = {
    "PMMA": ("PMMA", "Poly(methyl methacrylate), PMMA", "polymer"),
    "PS": ("PS", "Polystyrene", "polymer"),
    "PC": ("PC", "Polycarbonate", "polymer"),
    "E48R": ("E48R", "Zeonex E48R", "polymer"),
}
BOOKS = {
    "PMMA": ("organic", "poly_methyl_methacrylate"),
    "PS": ("organic", "polystyrene"),
    "PC": ("organic", "polycarbonate"),
    "E48R": ("other", "ZeonexE48R"),
}


def pdf(path: Path) -> str:
    from pypdf import PdfReader
    return "\n".join(p.extract_text() or "" for p in PdfReader(path).pages)


def zeon_rows(staging: Path):
    glasses, props = [], []
    for grade in GRADES:
        s = polymers.zeon(pdf(staging / "zeon" / f"ZEONEX_{grade}_V2026_09_29.pdf"))
        if s["grade"] != grade:
            raise ValueError(f"the sheet for {grade} names {s['grade']}")
        gid = f"ZEON-ZEONEX-{grade}"
        glasses.append(dict(
            glass_id=gid, manufacturer_id="ZEON", glass_name=f"ZEONEX {grade}",
            manufacturer_code=grade, glass_family="Cyclo-olefin polymer",
            material_class="polymer", status="standard",
            description=(f"Cyclo-olefin polymer, optical grade, from the maker's data "
                         f"sheet. n_d only: it prints no Abbe number. {s['remark']}")))
        for name, (value, unit, note) in s["properties"].items():
            props.append(dict(
                glass_id=gid, property=name, value=f"{value:g}", unit=unit,
                reference_wavelength_nm="587.6" if name == "refractive_index_nd" else "",
                data_type="manufacturer", source_id=ZEON, notes=note))
    return pd.DataFrame(glasses), pd.DataFrame(props)


def literature_rows():
    out = import_refractiveindex(PAGES, LITERATURE, access_date=ACCESSED)
    src = out["sources"]
    names = {p.stem.split("__")[1].upper(): p.stem.split("__")[1]
             for p in PAGES.glob("*/*.yml")}
    for i, sid in zip(src.index, src["source_id"]):
        key, page = sid.removeprefix("RII-").split("-", 1)
        shelf, book = BOOKS[key]
        src.loc[i, "source_url"] = (
            f"https://refractiveindex.info/?shelf={shelf}&book={book}&page={names[page]}")
    return out


def upsert(name: str, new: pd.DataFrame, key: str, gone) -> None:
    """Rows of data/normalized/<name>.csv that `gone` marks are replaced by `new`."""
    path = NORM / f"{name}.csv"
    old = pd.read_csv(path, dtype=str, keep_default_na=False)
    old = old[~gone(old)]
    new = new.reindex(columns=old.columns).fillna("")
    merged = pd.concat([old, new], ignore_index=True)
    if key:
        merged = merged.sort_values(key, kind="stable")
    merged.to_csv(path, index=False, lineterminator="\n")
    print(f"{name}: {len(new)} rows")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--staging", type=Path, default=ROOT / "data" / "staging" / "official")
    glasses, props = zeon_rows(ap.parse_args().staging)
    lit = literature_rows()
    glasses = pd.concat([glasses, lit["glasses"]], ignore_index=True)
    props = pd.concat([props, lit["properties"]], ignore_index=True)
    sources = pd.concat([pd.DataFrame([ZEON_SOURCE]), lit["sources"]], ignore_index=True)
    ids = set(glasses["glass_id"])

    def mine(column, values):
        return lambda old: old[column].isin(values)

    upsert("glasses", glasses, ["manufacturer_id", "glass_id"], mine("glass_id", ids))
    upsert("properties", props, "glass_id", mine("glass_id", ids))
    upsert("sellmeier", lit["sellmeier"], "glass_id", mine("glass_id", ids))
    upsert("sources", sources, "", mine("source_id", set(sources["source_id"])))
    upsert("manufacturers", pd.DataFrame([MAKER]), "manufacturer_id",
           mine("manufacturer_id", {"ZEON"}))
    if not lit["spectral"].empty:
        upsert("spectral_nk", lit["spectral"], "", mine("glass_id", ids))
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_data_manifest.py")],
                   check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
