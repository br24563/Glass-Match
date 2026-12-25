"""Optical polymers: Zeon's grade sheets and the measured literature pages."""
import pytest

from glassmatch import same_material
from glassmatch.database import load_default_database
from glassmatch.importers import polymers

# The layout pypdf gives for a ZEONEX optical grade sheet (figures of 360R).
SHEET = """ZEONEX® 360R
Optical Grade
Property Value Unit Test Standard
Physical Properties
Specific gravity 0.95 - ASTM D792
Melt flow rate (MFR) (260 ⁰C, 21.18 N) 18 g/10min ISO 1133
Water absorption (23 ⁰C-sat) <0.01 % ASTM D570
Optical Properties
Refractive index 1.509 nd ASTM D542
Light transmittance 92 % ASTM D1003
Thermal Properties
Glass transition temperature 121 ⁰C JIS K7121
Coefficient of thermal expansion 7 x 10-5 cm/cm ⁰C ASTM E831
"""
GRADES = {"K22R": (1.535, 1.02, 143, 60), "K26R": (1.535, 1.02, 143, 60),
          "T62R": (1.535, 1.03, 154, 60), "360R": (1.509, 0.95, 121, 70)}


@pytest.fixture(scope="module")
def db():
    return load_default_database()


def properties(db, gid):
    p = db.properties[db.properties.glass_id == gid]
    return {r.property: r for r in p.itertuples()}


def test_sheet_values_and_units():
    s = polymers.zeon(SHEET)
    assert s["grade"] == "360R"
    got = {k: (v, unit) for k, (v, unit, _) in s["properties"].items()}
    assert got == {"refractive_index_nd": (1.509, ""), "density": (0.95, "g/cm3"),
                   "tg": (121, "C"), "cte": (70, "1e-6/K")}
    assert "<0.01 %" in s["remark"] and "92 %" in s["remark"]


def test_sheet_notes_state_what_the_figures_are():
    notes = {k: n for k, (_, _, n) in polymers.zeon(SHEET)["properties"].items()}
    assert all("Typical value" in n for n in notes.values())
    assert "DSC" in notes["tg"] and "JIS K7121" in notes["tg"]
    assert "temperature range not stated" in notes["cte"]
    assert "Specific gravity" in notes["density"]


def test_a_sheet_without_an_index_is_refused():
    with pytest.raises(ValueError, match="Refractive index"):
        polymers.zeon(SHEET.replace("Refractive index 1.509 nd ASTM D542\n", ""))


def test_a_medical_grade_is_refused():
    with pytest.raises(ValueError, match="Optical Grade"):
        polymers.zeon(SHEET.replace("Optical Grade", "Medical Grade"))


@pytest.mark.parametrize("grade", sorted(GRADES))
def test_shipped_zeon_grade(db, grade):
    gid = f"ZEON-ZEONEX-{grade}"
    g = db.glasses[db.glasses.glass_id == gid].iloc[0]
    assert (g.material_class, g.status, g.glass_name) == \
        ("polymer", "standard", f"ZEONEX {grade}")
    p = properties(db, gid)
    nd, density, tg, cte = GRADES[grade]
    assert float(p["refractive_index_nd"].value) == nd
    assert (float(p["density"].value), float(p["tg"].value),
            float(p["cte"].value)) == (density, tg, cte)
    # Zeon prints no Abbe number: none is stored, and nothing made up for one.
    assert "abbe_number_vd" not in p
    assert gid not in set(db.sellmeier.glass_id)
    assert gid not in set(db.transmission.glass_id)


def test_zeon_grades_are_not_hidden(db):
    s = db.summary_frame()
    tiers = dict(zip(s.glass_id, s.data_tier))
    assert all(tiers[f"ZEON-ZEONEX-{g}"] != "unverified_mirror" for g in GRADES)


# n_d and V_d worked out from each page's own coefficients. The pages disagree
# (PMMA 53 and 59; E48R 52, where the maker's figure is 56): they are stored as
# published.
@pytest.mark.parametrize("gid, nd, vd", [
    ("RII-PMMA-SULTANOVA", 1.4906, 53.2),
    ("RII-PMMA-BEADIE", 1.4925, 59.3),
    ("RII-PS-SULTANOVA", 1.5916, 29.5),
    ("RII-PC-SULTANOVA", 1.5848, 27.8),
    ("RII-E48R-SULTANOVA", 1.5305, 51.8),
])
def test_shipped_literature_page(db, gid, nd, vd):
    g = db.glasses[db.glasses.glass_id == gid].iloc[0]
    assert (g.manufacturer_id, g.material_class) == ("RII", "polymer")
    rows = db.properties[(db.properties.glass_id == gid)
                         & (db.properties.property == "n_at_reference")]
    n = {float(w): float(v) for w, v in
         zip(rows.reference_wavelength_nm, rows.value)}
    assert n[587.6] == pytest.approx(nd, abs=0.00005)
    assert (n[587.6] - 1) / (n[486.1] - n[656.3]) == pytest.approx(vd, abs=0.05)
    src = db.sources[db.sources.source_id == gid].iloc[0]
    assert "CC0" in src.license
    assert "shelf=main" not in src.source_url


def test_the_two_pmma_pages_are_one_material(db):
    keys = same_material.material_keys(db)
    assert keys["RII-PMMA-SULTANOVA"] == keys["RII-PMMA-BEADIE"]
    assert keys["RII-PMMA-SULTANOVA"] != keys["RII-PS-SULTANOVA"]


def test_the_mirrors_e48r_is_the_measured_e48r(db):
    keys = same_material.material_keys(db)
    assert keys["ZEON-E48R"] == keys["RII-E48R-SULTANOVA"]
    # 360R is a grade of its own, not the mirror's 330R.
    assert keys["ZEON-330R"] != keys["ZEON-ZEONEX-360R"]
