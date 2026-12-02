"""Finding a material by name, glass code or crystal material - and never
guessing when a query means several."""
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from glassmatch import lookup
from glassmatch.database import GlassDatabase
from glassmatch.matching import DEFAULT_WEIGHTS, match_glasses, one_row_per_material

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def db():
    return GlassDatabase.load()


def test_glass_code_is_recognised_in_the_forms_people_write():
    assert lookup.glass_code_of("517642") == "517642"
    assert lookup.glass_code_of("517642.251") == "517642"
    assert lookup.glass_code_of("517/642") == "517642"
    assert lookup.glass_code_of("N-BK7") is None
    assert lookup.glass_code_of("51764") is None
    assert lookup.glass_code_of("5176421") is None


def test_a_glass_code_finds_every_glass_that_carries_it(db):
    hits = lookup.find(db, "517642")
    assert set(hits["match"]) == {"code"}
    assert {"SCHOTT-N-BK7", "HOYA-BSC7", "CDGM-H-K9L"} <= set(hits["glass_id"])
    # Buyable glasses come before obsolete ones.
    obsolete = list(hits["status"] == "obsolete")
    assert obsolete == sorted(obsolete)
    # Several glasses share a code, so it is never resolved to one of them.
    with pytest.raises(LookupError, match="glass code of"):
        lookup.resolve(db, "517642")
    assert lookup.resolve(db, "517642", maker="HOYA") == "HOYA-BSC7"


def test_names_resolve_with_or_without_hyphens(db):
    assert lookup.resolve(db, "N-BK7") == "SCHOTT-N-BK7"
    assert lookup.resolve(db, "n-bk7") == "SCHOTT-N-BK7"
    assert lookup.resolve(db, "NBK7") == "SCHOTT-N-BK7"
    assert lookup.resolve(db, "SCHOTT-N-BK7") == "SCHOTT-N-BK7"
    assert lookup.find(db, "NBK7")["match"].iloc[0] == "name~"


def test_an_ambiguous_name_lists_its_candidates_instead_of_picking(db):
    with pytest.raises(LookupError) as e:
        lookup.resolve(db, "BK7")
    assert "SCHOTT-BK7" in str(e.value) and "SUMITA-BK7" in str(e.value)
    assert lookup.resolve(db, "BK7", maker="SUMITA") == "SUMITA-BK7"


def test_a_crystal_is_found_by_formula_name_or_common_name(db):
    for q, fam in (("fused silica", "Silicon dioxide (fused silica / quartz)"),
                   ("quartz", "Silicon dioxide (fused silica / quartz)"),
                   ("SiO2", "Silicon dioxide (fused silica / quartz)"),
                   ("calcium fluoride", "Calcium fluoride (fluorite)"),
                   ("fluorite", "Calcium fluoride (fluorite)"),
                   ("YAG", "Yttrium aluminium garnet (YAG)")):
        hits = lookup.find(db, q, every_kind=True)
        mat = hits[hits["match"] == "material"]
        assert len(mat) > 1, q
        fams = set(db.glasses.set_index("glass_id").loc[mat["glass_id"],
                                                        "glass_family"])
        assert fams == {fam}, q
    # Many measurements of one material: listed, not resolved to one.
    with pytest.raises(LookupError, match="measured by"):
        lookup.resolve(db, "fused silica")


def test_find_shows_the_catalog_entry_and_the_literature_pages(db):
    """'CaF2' is a catalog name (a mirror entry) and a crystal: `find` with
    every_kind lists both; resolve keeps to the catalog name, as before."""
    hits = lookup.find(db, "CaF2", every_kind=True)
    assert list(dict.fromkeys(hits["match"])) == ["name", "material"]
    assert hits["glass_id"].iloc[0] == "INFRARED-CAF2"
    assert lookup.resolve(db, "CaF2") == "INFRARED-CAF2"


def test_part_of_a_name_is_listed_but_never_resolved(db):
    hits = lookup.find(db, "S-FPL5")
    assert set(hits["match"]) == {"contains"} and "OHARA-S-FPL53" in set(hits["glass_id"])
    with pytest.raises(LookupError, match="names containing it"):
        lookup.resolve(db, "S-FPL5")
    assert lookup.find(db, "no-such-glass-xyz").empty
    with pytest.raises(LookupError, match="no glass named"):
        lookup.resolve(db, "no-such-glass-xyz")


def test_one_row_per_material_keeps_the_best_ranked_and_counts_the_rest():
    rows = [{"glass_id": g, "glass": g, "manufacturer": "M",
             "manufacturer_id": "M", "family": "", "material_class": "crystal",
             "status": "standard", "nd": 1.5, "vd": 60.0, "density": 2.5,
             "cte": 7.0} for g in ("SI-A", "SI-B", "GE-A", "N-BK7", "SI-C")]
    trans = {"SI-A": 90.0, "SI-B": 99.0, "SI-C": 95.0, "GE-A": 97.0, "N-BK7": 98.0}
    ranked = match_glasses(pd.DataFrame(rows), {"transmission_min": 80.0},
                           DEFAULT_WEIGHTS, transmissions=trans)
    ranked.attrs["marker"] = 7
    keys = {"SI-A": "RII:Si", "SI-B": "RII:Si", "SI-C": "RII:Si",
            "GE-A": "RII:Ge"}
    out = one_row_per_material(ranked, keys)
    assert list(out["glass_id"]) == ["SI-B", "N-BK7", "GE-A"]
    assert list(out["measurements"]) == [3, 1, 1]
    assert out.attrs["marker"] == 7
    assert one_row_per_material(ranked.iloc[0:0], keys).empty


def _cli(*args):
    return subprocess.run([sys.executable, "-m", "glassmatch.cli", *args],
                          capture_output=True, text=True, cwd=ROOT)


def test_cli_find_and_info_by_code():
    out = _cli("find", "517642")
    assert out.returncode == 0 and "SCHOTT-N-BK7" in out.stdout
    assert "glass code" in out.stdout
    assert _cli("find", "no-such-glass-xyz").returncode == 1
    info = _cli("info", "517642")
    assert info.returncode != 0 and "glass code of" in info.stderr
    assert _cli("info", "NBK7").stdout.startswith("SCHOTT-N-BK7")


def test_cli_search_folds_measurements_and_gives_ir_rows_an_index():
    """Silicon is one row standing for several measurements, and materials
    with no catalog n_d are judged on n at the band centre, not NaN."""
    base = ("search", "--band", "3:5", "--require-band-data", "--top", "400",
            "--csv")
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        a, b = Path(d) / "a.csv", Path(d) / "b.csv"
        one = _cli(*base, str(a))
        every = _cli(*base, str(b), "--all-pages")
        assert one.returncode == 0 and every.returncode == 0
        fa, fb = pd.read_csv(a), pd.read_csv(b)
    si_a = fa[fa["glass_id"].str.startswith("RII-SI-")]
    si_b = fb[fb["glass_id"].str.startswith("RII-SI-")]
    assert len(si_a) == 1 and len(si_b) > 1
    assert int(si_a["measurements"].iloc[0]) == len(si_b)
    assert "folded into their best-ranked one" in one.stderr
    assert "folded" not in every.stderr
    assert "n at 4000 nm" in one.stderr
    assert 3.3 < float(si_a["nd"].iloc[0]) < 3.5
    irg = fa[fa["glass_id"] == "SCHOTT-IRG22"]
    assert 2.4 < float(irg["nd"].iloc[0]) < 2.6


def test_cli_n_ref_sets_the_wavelength_ir_rows_are_judged_at():
    out = _cli("search", "--band", "8:12", "--nd", "3.9:4.1", "--n-ref", "10000",
               "--all-temperatures", "--include-mirrors", "--top", "50")
    assert out.returncode == 0
    assert "n at 10000 nm" in out.stderr
    assert "GERMANIUM" in out.stdout.upper() or "RII-GE-" in out.stdout
