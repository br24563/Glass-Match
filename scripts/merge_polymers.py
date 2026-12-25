"""Import optical polymers.

    python scripts/merge_polymers.py

Measured PMMA, polystyrene, polycarbonate and Zeonex E48R pages of
refractiveindex.info (CC0, committed under
data/spectral/refractiveindex_info_polymers). No maker's polymer data is read:
the terms do not allow it (docs/VALIDATION.md section 18). Re-running replaces
this script's rows and nothing else; rebuilds MANIFEST.json.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from glassmatch.importers.refractiveindex_yaml import import_refractiveindex  # noqa: E402

NORM = ROOT / "data" / "normalized"
PAGES = ROOT / "data" / "spectral" / "refractiveindex_info_polymers"
ACCESSED = "2026-12-25"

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
    lit = literature_rows()
    glasses, props, sources = lit["glasses"], lit["properties"], lit["sources"]
    ids = set(glasses["glass_id"])

    def mine(column, values):
        return lambda old: old[column].isin(values)

    upsert("glasses", glasses, ["manufacturer_id", "glass_id"], mine("glass_id", ids))
    upsert("properties", props, "glass_id", mine("glass_id", ids))
    upsert("sellmeier", lit["sellmeier"], "glass_id", mine("glass_id", ids))
    upsert("sources", sources, "", mine("source_id", set(sources["source_id"])))
    if not lit["spectral"].empty:
        upsert("spectral_nk", lit["spectral"], "", mine("glass_id", ids))
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_data_manifest.py")],
                   check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
