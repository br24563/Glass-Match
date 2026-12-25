"""Anisotropic crystals: a value states its axis and is never read as the
isotropic one. Fused silica and crystal quartz share a catalog family and are
kept apart page by page."""
import pandas as pd
import pytest

from glassmatch import material_properties as mp
from glassmatch import thermal
from glassmatch.database import GlassDatabase

SAPPHIRE = "Aluminium oxide (sapphire)"
SIO2 = "Silicon dioxide (fused silica / quartz)"


@pytest.fixture(scope="module")
def db():
    return GlassDatabase.load()


def _row(prop="cte", axis="parallel c", value=5.0, **kw):
    r = {"material": SAPPHIRE, "property": prop, "value": value,
         "unit": "g/cm3" if prop == "density" else "1e-6/K",
         "wavelength_um": "", "temperature": "", "basis": "",
         "conditions": "20 C" if prop == "cte" else "", "axis": axis,
         "data_type": mp.DATA_TYPE, "source_id": "A", "confirmed_by": "B",
         "confirmed_value": value, "disputed": "", "notes": ""}
    r.update(kw)
    return r


def _dndt(axis, value, wl="0.6328", **kw):
    return _row("dn_dt", axis, value, wavelength_um=wl, temperature="20 C",
                basis="absolute", **kw)


def _problems(*rows):
    return "\n".join(mp.problems(pd.DataFrame(list(rows))))


@pytest.mark.parametrize("row,message", [
    (_row(axis=""), "needs an axis"),
    (_row("knoop_hardness", "", 2000), "needs an axis"),
    (_dndt("", 13.0), "needs an axis"),
    (_row(axis="c"), "axis must be"),
    (_dndt("parallel c", 13.0), "axis must be"),
    (_row("density", "parallel c", 3.98), "density has no axis"),
    (_row(material="Germanium"), "isotropic"),
    (_row(material=SIO2, axis=""), "fused silica or crystalline quartz"),
])
def test_axis_rules(row, message):
    assert message in _problems(row)


def test_one_row_per_axis_is_not_a_duplicate():
    assert _problems(_row(axis="parallel c"),
                     _row(axis="perpendicular c"),
                     _dndt("o", 13.0), _dndt("e", 14.0),
                     _row("knoop_hardness", "not stated", 2000),
                     _row("density", "", 3.98)) == ""
    assert "twice" in _problems(_row(), _row())


def _sapphire(rows):
    glasses = pd.DataFrame([
        {"glass_id": g, "manufacturer_id": "RII", "glass_name": g,
         "glass_family": SAPPHIRE, "optic_axis": a, "material_class": "crystal"}
        for g, a in (("AL-O", "o"), ("AL-E", "e"), ("AL", ""))])
    d = GlassDatabase(glasses=glasses,
                      properties=pd.DataFrame(columns=["glass_id", "property",
                                                       "value", "data_type"]))
    mp.attach(d, pd.DataFrame(rows))
    return d


def test_an_axis_value_is_never_the_isotropic_one():
    d = _sapphire([_row(axis="parallel c", value=5.3),
                   _row(axis="average", value=5.6),
                   _row("knoop_hardness", "parallel c", 2000),
                   _row("density", "", 3.98)])
    for gid in ("AL-O", "AL-E", "AL"):
        assert d.property_value(gid, "cte") is None
        assert d.property_value(gid, "knoop_hardness") is None
        assert d.property_value(gid, "density") == 3.98


def test_an_axis_value_is_shown_with_its_axis():
    d = _sapphire([_row(axis="parallel c", value=5.3),
                   _row(axis="average", value=5.6),
                   _row("knoop_hardness", "(0001) plane", 2000)])
    text = "\n".join(head for head, _ in mp.describe(d, "AL"))
    assert "CTE (parallel to c)" in text and "5.3" in text
    assert "CTE (average, no axis)" in text and "5.6" in text
    assert "Knoop hardness ((0001) plane)" in text
    assert "not used for scoring" in text


def test_dndt_reaches_only_the_ray_it_was_measured_on():
    d = _sapphire([_dndt("o", 13.0), _dndt("e", 14.0),
                   _dndt("average", 99.0, wl="1.06")])
    assert thermal.dn_dt(d, "AL-O", 632.8, 20, 40)["dn_dt"] == pytest.approx(13.0)
    assert thermal.dn_dt(d, "AL-E", 632.8, 20, 40)["dn_dt"] == pytest.approx(14.0)
    assert thermal.dn_dt(d, "AL", 632.8, 20, 40)["dn_dt"] is None
    assert thermal.dn_dt(d, "AL-O", 1060, 20, 40)["dn_dt"] is None
    o = "\n".join(head for head, _ in mp.describe(d, "AL-O"))
    assert "ordinary" in o and "extraordinary" not in o


def test_the_summary_dndt_follows_the_ray():
    d = _sapphire([_dndt("o", 13.0, wl="0.5875618"),
                   _dndt("e", 14.0, wl="0.5875618")])
    assert d.property_value("AL-O", mp.SUMMARY_DNDT) == 13.0
    assert d.property_value("AL-E", mp.SUMMARY_DNDT) == 14.0
    assert d.property_value("AL", mp.SUMMARY_DNDT) is None


@pytest.mark.parametrize("gid,material", [
    ("RII-SIO2-MALITSON", "Fused silica"),
    ("RII-SIO2-AROSA", "Fused silica"),
    ("RII-SIO2-FRANTA", "Fused silica"),
    ("RII-SIO2-POPOVA", "Fused silica"),
    ("RII-SIO2-GHOSH-O", "Crystalline quartz"),
    ("RII-SIO2-RADHAKRISHNAN-E", "Crystalline quartz"),
    ("RII-SIO2-NYAKUCHENA", None),          # microspheres, form not stated
    ("RII-SIO2-GAO", None),                 # a deposited layer
])
def test_silica_pages_are_told_apart(gid, material):
    assert mp.material_of(gid, SIO2) == material


def test_fused_silica_and_quartz_never_share_a_value():
    glasses = pd.DataFrame([
        {"glass_id": g, "manufacturer_id": "RII", "glass_name": g,
         "glass_family": SIO2, "optic_axis": a, "material_class": "crystal"}
        for g, a in (("RII-SIO2-MALITSON", ""), ("RII-SIO2-GHOSH-O", "o"),
                     ("RII-SIO2-NYAKUCHENA", ""))])
    d = GlassDatabase(glasses=glasses,
                      properties=pd.DataFrame(columns=["glass_id", "property",
                                                       "value", "data_type"]))
    mp.attach(d, pd.DataFrame([
        _row("density", "", 2.2, material="Fused silica"),
        _row("cte", "", 0.5, material="Fused silica"),
        _row("density", "", 2.65, material="Crystalline quartz"),
        _row("cte", "parallel c", 7.0, material="Crystalline quartz")]))
    assert d.property_value("RII-SIO2-MALITSON", "density") == 2.2
    assert d.property_value("RII-SIO2-MALITSON", "cte") == 0.5
    assert d.property_value("RII-SIO2-GHOSH-O", "density") == 2.65
    assert d.property_value("RII-SIO2-GHOSH-O", "cte") is None
    assert d.property_value("RII-SIO2-NYAKUCHENA", "density") is None
    assert "7" not in str(mp.describe(d, "RII-SIO2-MALITSON"))
    assert "parallel to c" in str(mp.describe(d, "RII-SIO2-GHOSH-O"))


@pytest.mark.parametrize("gid", [
    "RII-AL2O3-KISCHKAT", "RII-AL2O3-BOIDIN", "RII-GE-AMOTCHKINA",
    "RII-ZNSE-AMOTCHKINA", "RII-SI-WANG-25C", "RII-MGF2-FRANTA",
    "RII-LAF3-AMOTCHKINA", "RII-TE-CIESIELSKI", "RII-TE-GUO-O",
    "RII-SIO2-FRANTA-25C"])
def test_thin_film_pages_get_no_bulk_value(db, gid):
    """Their names do not say "film"; their references do."""
    assert db.get_glass_row(gid) is not None
    table = mp.read(db.data_dir)
    assert gid not in set(mp.rows_for(db.glasses, table)["glass_id"])
    assert mp.describe(db, gid) == []
