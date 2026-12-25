"""Import the makers' published cross-reference tables -> equivalents.csv.

    python scripts/merge_cross_references.py [--staging DIR]

Reads the files listed in TABLES from data/staging/official (not committed),
matches each named glass exactly to a glass in the database
(glassmatch/importers/crossref_tables.py), and replaces the pairs of those
sources in data/normalized/equivalents.csv. What each maker states about a
pair is kept in `relation` (glassmatch/crossref.py). Names with no glass in
the database are written to docs/validation/crossref_unmatched.csv with the
cause, and counted. Rebuilds MANIFEST.json. HIKARI's pairs come with its
workbook, from scripts/merge_agf.py.

HOYA publishes an index too. It is not read: its site's terms require written
permission to reproduce content.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from glassmatch import crossref  # noqa: E402
from glassmatch.importers import crossref_tables as ct  # noqa: E402

NORM = ROOT / "data" / "normalized"
UNMATCHED = ROOT / "docs" / "validation" / "crossref_unmatched.csv"
LICENCE = "all rights reserved, no reuse terms stated; file stays local, only pairs of names committed"

TABLES = [
    {"file": "official/ohara/cross-reference-2026-01.pdf", "read": "sheet",
     "maker": "OHARA", "kind": crossref.SIMILAR,
     "source": {
         "source_id": "OHARA-XREF-SHEET-2026-01", "manufacturer": "OHARA",
         "source_name": "OHARA Corporation optical glass cross reference sheet",
         "source_url": "https://oharacorp.com/wp-content/uploads/2026/12/cross-reference-2026-01.pdf",
         "source_document": "cross-reference-2026-01.pdf, page 2",
         "publication_date": "2026-01", "access_date": "2026-12-24",
         "license": LICENCE,
         "notes": "The sheet calls itself a cross reference guide between similar "
                  "glass types and says to consult the catalog before substituting. "
                  "The site's Terms of Use page (read 2026-12-24) holds a privacy "
                  "policy only."}},
    {"file": "official/ohara/comparative-table-recommended-glasses_20261224.html",
     "read": "html", "maker": "OHARA", "kind": crossref.COMPARED,
     "source": {
         "source_id": "OHARA-XREF-WEB-2026-12-24", "manufacturer": "OHARA",
         "source_name": "OHARA comparative table of recommended glasses",
         "source_url": "https://www.ohara-inc.co.jp/en/product/01002/",
         "source_document": "web page, two tables", "publication_date": "",
         "access_date": "2026-12-24", "license": LICENCE,
         "notes": "Glass types and codes side by side. The page does not say on what "
                  "basis, nor what brackets mean. No terms of use found on the site; "
                  "copyright notice only."}},
    {"file": "official/cdgm/CDGM202609.pdf", "read": "index",
     "pages": range(57, 67), "maker": "CDGM", "kind": crossref.CODE,
     "source": {
         "source_id": "CDGM-PDF-2026-09", "manufacturer": "CDGM",
         "source_name": "CDGM optical glass data sheet, section 9 Index Catalog",
         "source_url": "https://www.cdgmgd.com/go.htm?k=ge_lei_xia_zai&url=downList",
         "source_document": "CDGM202609.pdf, pages 57-66",
         "publication_date": "2026-09", "access_date": "2026-12-24",
         "license": LICENCE,
         "notes": "Page 37: equality of glass type refers to a similar glass code; "
                  "composition differs between the makers. What brackets mean is not "
                  "stated. No terms of use found in the book or on the download "
                  "page; copyright notice only."}},
]
NOTES = {
    crossref.SIMILAR: "Listed by the manufacturer as a similar glass type; verify "
                      "melt data before substitution.",
    crossref.COMPARED: "Side by side in the manufacturer's table; verify the "
                       "datasheet and melt data before substitution.",
    crossref.CODE: "The manufacturer states a similar glass code only, not a "
                   "similar composition; compare the datasheets.",
}


def read(job: dict, staging: Path) -> list:
    path = staging / job["file"]
    if job["read"] == "html":
        return ct.html_rows(path.read_text(encoding="utf-8"))
    import pypdf
    pages = pypdf.PdfReader(path).pages
    if job["read"] == "sheet":
        return ct.sheet_rows(pages[1].extract_text().splitlines())
    rows = []
    for number in job["pages"]:
        chars = []

        def visit(text, cm, tm, font, size, chars=chars):
            if text.strip():
                x, y = tm[4] * cm[0] + cm[4], tm[5] * cm[3] + cm[5]
                chars.append((round(x, 1), round(y, 1), text))
        pages[number - 1].extract_text(visitor_text=visit)
        rows += ct.index_rows(chars)
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--staging", type=Path, default=ROOT / "data" / "staging")
    staging = ap.parse_args().staging
    missing = [j["file"] for j in TABLES if not (staging / j["file"]).exists()]
    if missing:
        print("not staged:", ", ".join(missing))
        return 1
    ids = set(pd.read_csv(NORM / "glasses.csv", usecols=["glass_id"])["glass_id"].astype(str))
    pairs, unmatched = [], []
    for job in TABLES:
        sid, rows = job["source"]["source_id"], read(job, staging)
        found, missed = ct.resolve(rows, job["maker"], ids)
        pairs += [{"glass_id_a": a, "glass_id_b": b,
                   "relation": crossref.relation(job["kind"], r.bracketed),
                   "source_id": sid, "notes": NOTES[job["kind"]]} for a, b, r in found]
        unmatched += [{"source_id": sid, "glass": f"{job['maker']} {r.own}",
                       "named_glass": f"{r.maker} {r.name}", "cause": why}
                      for r, why in missed]
        print(f"{sid}: {len(rows)} named glasses, {len(found)} pairs "
              f"({sum(r.bracketed for *_, r in found)} in brackets), "
              f"{len(rows) - len(found) - len(missed)} repeated, not matched: "
              f"{dict(Counter(w for _, w in missed))}")

    sids = [j["source"]["source_id"] for j in TABLES]
    eq = pd.read_csv(NORM / "equivalents.csv")
    eq = pd.concat([eq[~eq["source_id"].isin(sids)], pd.DataFrame(pairs)],
                   ignore_index=True)
    eq.sort_values(["glass_id_a", "glass_id_b", "source_id"], kind="stable").to_csv(
        NORM / "equivalents.csv", index=False, lineterminator="\n")
    src = pd.read_csv(NORM / "sources.csv", dtype=str, keep_default_na=False)
    src = pd.concat([src[~src["source_id"].isin(sids)],
                     pd.DataFrame([j["source"] for j in TABLES])], ignore_index=True)
    src.to_csv(NORM / "sources.csv", index=False, lineterminator="\n")
    pd.DataFrame(unmatched).to_csv(UNMATCHED, index=False, lineterminator="\n")
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "build_data_manifest.py")],
                          check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
