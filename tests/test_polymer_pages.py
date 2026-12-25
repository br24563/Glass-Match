"""Optical polymers: the measured literature pages of refractiveindex.info."""
import pytest

from glassmatch import same_material
from glassmatch.database import load_default_database


@pytest.fixture(scope="module")
def db():
    return load_default_database()


# Zeon's own site forbids reuse without permission and its US subsidiary's only
# says nothing: no value from either ships. Its mirror entries are all there is.
def test_nothing_from_zeons_own_documents_ships(db):
    tiers = db.data_tiers()
    ours = db.glasses[db.glasses.manufacturer_id == "ZEON"].glass_id
    assert {tiers[g] for g in ours} == {"unverified_mirror"}
    assert not db.sources.source_url.astype(str).str.contains("zeon").any()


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
