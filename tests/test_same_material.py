"""One material under several entries (glassmatch.same_material): never an
alternative to itself, whatever source an entry is from - and a third-party
mirror's numbers never pass into a verified entry."""
import copy

import pandas as pd
import pytest

from glassmatch import alternatives as alt
from glassmatch import band
from glassmatch.database import load_default_database
from glassmatch.matching import one_row_per_material

LWIR = band.PRESETS["LWIR (8 / 10 / 12 um)"]


@pytest.fixture(scope="module")
def db():
    return load_default_database()


@pytest.fixture(scope="module")
def keys(db):
    return band.material_keys(db)


@pytest.fixture(scope="module")
def shared(db):
    return alt.Shared(db)


def _mirrors(db):
    s = db.summary_frame().set_index("glass_id")
    return s["data_tier"] == "unverified_mirror"


@pytest.mark.parametrize("a, b", [
    ("INFRARED-GERMANIUM", "RII-GE-BURNETT"),
    ("INFRARED-GE_OLD", "INFRARED-GE_LONG"),
    ("INFRARED-SILICON", "RII-SI-LI-293K"),
    ("INFRARED-CAF2", "RII-CAF2-MALITSON"),
    ("INFRARED-ZNSE", "RII-ZNSE-CONNOLLY"),
    ("INFRARED-SAPPHIRE", "RII-AL2O3-MALITSON"),
    ("INFRARED-F_SILICA", "RII-SIO2-MALITSON"),
    ("INFRARED-CLEARTRAN", "INFRARED-CLRTR_OLD"),
    ("LIGHTPATH-PBH71", "OHARA-PBH71"),
    ("RPO-VC78", "SUMITA-VC78"),
    ("RPO-D-LAK70", "CDGM-D-LAK70"),
    ("LIGHTPATH-C0550", "CORNING-C0550"),
    ("CORNING-C05-50", "CORNING-C0550"),
    ("HIKARI-E-BAK1", "HIKARI-E-BAK1-MOLD4"),
    ("INFRARED-AMTIR1", "AMI-AMTIR-1"),
    ("LIGHTPATH-BD2", "LIGHTPATH-BD-2"),
])
def test_one_material_under_two_entries_has_one_key(keys, a, b):
    assert keys[a] == keys[b]


@pytest.mark.parametrize("a, b", [
    # one set of coefficients in the mirror, but two makers' glasses
    ("INFRARED-AMTIR3", "LIGHTPATH-BD2"),
    ("INFRARED-IRG100", "SCHOTT-IRG25"),
    # forms of one compound
    ("INFRARED-F_SILICA", "RII-SIO2-GHOSH-O"),
    ("RII-SIO2-MALITSON", "RII-SIO2-GHOSH-O"),
    ("INFRARED-CLEARTRAN", "RII-ZNS-DEBENHAM"),
    ("INFRARED-CLEARTRAN", "INFRARED-ZNS_BROAD"),
    ("INFRARED-ZNS_IR", "INFRARED-ZNS_VIS"),
    ("INFRARED-ZNS_IR", "RII-ZNS-DEBENHAM"),
    ("INFRARED-ZBLA", "INFRARED-ZBLAN"),
    # one glass as delivered and as moulded; two grades of one glass
    ("RPO-VC78", "RPO-VC78_MOLD"),
    ("RPO-D-LAK70", "RPO-D-LAK70_MOLD"),
    ("ARCHER-K-VC79M", "RPO-K-VC79_MOLD"),
    ("SCHOTT-N-BK7", "SCHOTT-N-BK7HT"),
    ("CDGM-H-K9L", "CDGM-H-K9L*"),
    # one name, two materials; one index, two makers
    ("INFRARED-BAF2", "HOYA-BAF2"),
    ("CDGM-BAF8", "SCHOTT-BAF8"),
    ("SUMITA-VC78", "SUMITA-K-VC78"),
    ("SCHOTT-N-BK7", "OHARA-S-BSL7"),
    ("LIGHTPATH-D-ZK3M", "ARCHER-L-BAL35M"),
])
def test_two_materials_or_forms_have_two_keys(keys, a, b):
    assert keys[a] != keys[b]


def test_the_table_names_entries_that_exist_and_links_only_mirrors(db, keys):
    from glassmatch import same_material
    mirror = _mirrors(db)
    others = pd.Series(keys)
    for gid, (material, why) in same_material.MIRROR_ENTRIES.items():
        assert mirror[gid], f"{gid} is not a mirror entry"
        assert why
        assert keys[gid] == material
        assert (others.drop(gid) == material).any(), f"{gid} is linked to nothing"


# Written out, not read from the keys: what each one must never be offered.
GERMANIUM = ("RII-GE-", "INFRARED-GERMANIUM", "INFRARED-GE_")
SILICON = ("RII-SI-", "INFRARED-SILICON")
ZNSE = ("RII-ZNSE-", "INFRARED-ZNSE")
CAF2 = ("RII-CAF2-", "INFRARED-CAF2")


@pytest.mark.parametrize("gid, same", [
    ("INFRARED-GERMANIUM", GERMANIUM), ("RII-GE-BURNETT", GERMANIUM),
    ("INFRARED-SILICON", SILICON), ("RII-SI-LI-293K", SILICON),
    ("INFRARED-ZNSE", ZNSE), ("RII-ZNSE-CONNOLLY", ZNSE),
    ("INFRARED-CAF2", CAF2), ("RII-CAF2-MALITSON", CAF2),
    ("INFRARED-CLEARTRAN", ("INFRARED-CLRTR_OLD",)),
    ("OHARA-PBH71", ("LIGHTPATH-PBH71",)),
    ("SUMITA-VC78", ("RPO-VC78",)),
    ("CORNING-C0550", ("CORNING-C05-50", "LIGHTPATH-C0550")),
    ("HIKARI-E-BAK1", ("HIKARI-E-BAK1-MOLD4",))])
@pytest.mark.parametrize("include_mirrors", [False, True])
def test_a_material_is_never_an_alternative_to_itself(db, shared, gid, same,
                                                      include_mirrors):
    r = alt.find_alternatives(db, gid, include_mirrors=include_mirrors,
                              include_obsolete=True, shared=shared)
    assert len(r.table)
    offered = [g for g in r.table["glass_id"]
               if g.startswith(same) and g != "RPO-VC78_MOLD"]
    assert offered == []


def test_a_verified_entry_stands_for_its_material(db, keys, shared):
    """With mirrors included a material is listed once, by the verified entry
    where there is one, and with what that entry had without them."""
    mirror = _mirrors(db)
    without = alt.find_alternatives(db, "RII-ZNSE-CONNOLLY", band=LWIR,
                                    limits={"n": 3.0, "v": 1e5}, shared=shared).table
    table = alt.find_alternatives(db, "RII-ZNSE-CONNOLLY", band=LWIR,
                                  limits={"n": 3.0, "v": 1e5}, shared=shared,
                                  include_mirrors=True).table
    listed = [keys[g] for g in table["glass_id"]]
    assert len(listed) == len(set(listed))
    verified = {keys[g] for g in without["glass_id"]}
    assert "RII:Germanium" in verified
    assert not table["glass_id"].str.startswith("INFRARED-GE").any()
    assert not [g for g in table["glass_id"] if mirror[g] and keys[g] in verified]
    both = table[table["glass_id"].isin(without["glass_id"])].reset_index(drop=True)
    pd.testing.assert_frame_equal(both, without)


def _absorbing(db, ids):
    """The database with the mirror entries `ids` made to absorb."""
    d = copy.copy(db)
    d._row_lookups = {}         # its own cache of row positions
    t = db.spectral_nk.copy()
    assert not t["glass_id"].isin(ids).any()
    extra = pd.DataFrame([{**{c: None for c in t.columns}, "glass_id": g,
                           "wavelength_um": w / 1000, "n": 4.0, "k": 1e-3}
                          for g in ids for w in range(7000, 13001, 250)])
    d.spectral_nk = pd.concat([t, extra], ignore_index=True)
    return d


def test_mirror_data_never_reaches_a_verified_entry(db):
    """Germanium's mirror entries are given an absorption that would show, in
    a page's own transmission or in the one its material's pages share."""
    ids = ["INFRARED-GERMANIUM", "INFRARED-GE_OLD", "INFRARED-GE_LONG"]
    changed = _absorbing(db, ids)
    clean, spoiled = alt.Shared(db), alt.Shared(changed)
    pages = [g for g, k in clean.keys.items()
             if k == "RII:Germanium" and g not in ids]
    assert len(pages) == 19
    for g in pages:
        assert spoiled.transmits(g, LWIR) == clean.transmits(g, LWIR), g
    assert not set(ids) & {p for ps in spoiled.pages.values() for p in ps}
    for include_mirrors in (False, True):
        a, b = (alt.find_alternatives(
            d, "RII-ZNSE-CONNOLLY", band=LWIR, limits={"n": 3.0, "v": 1e5},
            include_mirrors=include_mirrors, shared=s).table
            for d, s in ((db, clean), (changed, spoiled)))
        ge = [t[t["glass_id"].str.startswith("RII-GE-")].reset_index(drop=True)
              for t in (a, b)]
        assert len(ge[0]) == 1
        pd.testing.assert_frame_equal(*ge)


def test_a_mirror_entry_borrows_no_transmission(shared):
    """Nor does one go the other way: which purity or form the mirror entry
    describes is not stated."""
    mwir = band.PRESETS["MWIR (3 / 4 / 5 um)"]
    assert shared.transmits("RII-SI-LI-293K", mwir)[0] is not None
    value, basis = shared.transmits("INFRARED-SILICON", mwir)
    assert value is None and "RII-" not in basis


def test_quartz_and_fused_silica_share_no_pages(shared):
    """Nor, then, a transmission: each is answered by its own form's pages."""
    pages = shared.pages
    assert "RII-SIO2-MALITSON" in pages[shared.keys["RII-SIO2-MALITSON"]]
    assert "RII-SIO2-MALITSON" not in pages.get(shared.keys["RII-SIO2-GHOSH-O"], [])


def test_one_row_per_material_prefers_a_verified_row():
    ranked = pd.DataFrame({
        "glass_id": ["M-GE", "M-SI", "GE-A", "GLASS", "GE-B"],
        "data_tier": ["unverified_mirror", "unverified_mirror", "literature",
                      "manufacturer", "literature"]})
    of = {"M-GE": "Ge", "GE-A": "Ge", "GE-B": "Ge", "M-SI": "Si"}
    out = one_row_per_material(ranked, of)
    assert list(out["glass_id"]) == ["M-SI", "GE-A", "GLASS"]
    assert list(out["measurements"]) == [1, 3, 1]


def test_only_materials_without_a_verified_entry_are_counted_as_mirror_only(
        db, keys, shared):
    """'N more known only from mirrors' leaves out a mirror of a material the
    list already has from a better source."""
    limits = {"n": 3.0, "v": 1e5}
    r = alt.find_alternatives(db, "RII-ZNSE-CONNOLLY", band=LWIR, limits=limits,
                              shared=shared)
    more = alt.find_alternatives(db, "RII-ZNSE-CONNOLLY", band=LWIR, limits=limits,
                                 shared=shared, include_mirrors=True)
    mirror = _mirrors(db)
    listed = {keys[g] for g in more.table["glass_id"] if mirror[g]}
    assert listed and r.hidden["mirror"] == len(listed)


def test_a_thin_film_lends_no_transmission_to_the_bulk_crystal(shared):
    """Absorption measured on a film, over 10 mm, is not the crystal's: one
    ZnSe film (48 % in the visible) made bulk ZnSe (76 %) "disagree"."""
    value, basis = shared.transmits("RII-ZNSE-CONNOLLY", None)
    assert value == pytest.approx(76.3, abs=0.1) and "AMOTCHKINA" not in basis
    swir = band.PRESETS[next(n for n in band.PRESETS if n.startswith("SWIR"))]
    value, basis = shared.transmits("RII-SI-LI-293K", swir)
    assert value == pytest.approx(54.7, abs=0.1) and "WANG" not in basis


def test_a_silica_page_that_states_no_form_lends_no_transmission(db):
    lent = {p for ps in alt.Shared(db).pages.values() for p in ps}
    assert "RII-SIO2-FRANTA" in lent
    assert not {"RII-SIO2-NYAKUCHENA", "RII-SIO2-GAO"} & lent
