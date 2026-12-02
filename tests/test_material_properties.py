"""Crystal bulk properties transcribed from vendor datasheets: the rules
that keep hand-entered values trustworthy, and where they are attached."""
import math

import pandas as pd
import pytest

from glassmatch import material_properties as mp
from glassmatch.database import GlassDatabase


@pytest.fixture(scope="module")
def db():
    return GlassDatabase.load()


def _row(**kw):
    r = {"material": "Silicon", "property": "density", "value": 2.329,
         "unit": "g/cm3", "conditions": "", "data_type": mp.DATA_TYPE,
         "source_id": "A", "confirmed_by": "B", "confirmed_value": 2.33,
         "notes": ""}
    r.update(kw)
    return r


def test_the_shipped_table_keeps_its_own_rules(db):
    table = mp.read(db.data_dir)
    assert len(table) > 0
    assert mp.problems(table, db.sources) == []
    assert set(table["data_type"]) == {mp.DATA_TYPE}


def test_problems_catches_every_broken_rule():
    sources = pd.DataFrame({"source_id": ["A", "B"]})
    bad = pd.DataFrame([
        _row(confirmed_by="A"),                                   # same sheet
        _row(material="Germanium", value=5.0, confirmed_value=5.4),  # disagree
        _row(material="NaCl", property="cte", value=44,
             confirmed_value=44, conditions=""),                  # no temperature
        _row(material="KBr", property="cte", value=43, confirmed_value=43,
             conditions="473 K"),                                 # outside -30/+70
        _row(material="CaF2", data_type="manufacturer"),          # wrong type
        _row(material="ZnSe", confirmed_by="NOT-A-SOURCE"),       # unknown source
        _row(material="Silicon"),                                 # duplicate
    ])
    found = "\n".join(mp.problems(bad, sources))
    for text in ("same datasheet", "differ by more than", "needs a stated "
                 "temperature", "data_type must be", "not in sources.csv",
                 "density twice"):
        assert text in found, text
    good = pd.DataFrame([_row(), _row(property="cte", value=2.55,
                                      confirmed_value=2.55, conditions="25 C")])
    assert mp.problems(good, sources) == []


def test_stated_temperature():
    assert mp.stated_temperature_c("300 K") == pytest.approx(26.85)
    assert mp.stated_temperature_c("25 C") == 25.0
    assert mp.stated_temperature_c("200 g indenter; (100)") is None


def _synthetic():
    glasses = pd.DataFrame([
        {"glass_id": g, "manufacturer_id": "RII", "glass_name": n,
         "glass_family": f, "optic_axis": a}
        for g, n, f, a in (
            ("SI-LI-293K", "Si (Li, 293 K)", "Silicon", ""),
            ("SI-LI-100K", "Si (Li, 100 K)", "Silicon", ""),
            ("SI-FILM", "Si (Foo, thin film)", "Silicon", ""),
            ("SI-HAS", "Si (Bar)", "Silicon", ""),
            ("AL-O", "Al2O3 (Malitson, o-ray)", "Sapphire", "o"),
            ("AL", "Al2O3 (Malitson)", "Sapphire", ""))])
    props = pd.DataFrame([{"glass_id": "SI-HAS", "property": "density",
                           "value": 2.4, "data_type": "manufacturer",
                           "source_id": "CAT"}])
    table = pd.DataFrame([
        _row(), _row(property="cte", value=2.55, confirmed_value=2.55,
                     conditions="25 C"),
        _row(material="Sapphire", value=3.98, confirmed_value=3.97),
        _row(material="Sapphire", property="cte", value=6.0,
             confirmed_value=6.0, conditions="300 K")])
    return GlassDatabase(glasses=glasses, properties=props), table


def test_attached_to_bulk_room_temperature_pages_only():
    db, table = _synthetic()
    added = mp.attach(db, table)
    got = {(g, p) for g, p in zip(db.properties["glass_id"],
                                  db.properties["property"])
           if g != "SI-HAS" or p != "density"}
    assert ("SI-LI-293K", "density") in got and ("SI-LI-293K", "cte") in got
    assert not any(g in ("SI-LI-100K", "SI-FILM") for g, _ in got)
    # A direction-dependent property is not given to one ray of a
    # birefringent crystal; density is.
    assert ("AL-O", "density") in got and ("AL-O", "cte") not in got
    assert ("AL", "cte") in got
    assert added == len(got)
    assert mp.attach(db, table) == 0          # once only


def test_never_replaces_a_value_from_another_source():
    db, table = _synthetic()
    mp.attach(db, table)
    assert db.property_value("SI-HAS", "density") == 2.4
    rows = db.property_provenance("SI-HAS", "density")
    assert [r["data_type"] for r in rows] == ["manufacturer"]
    # SI-HAS still gets the CTE, which nothing else gave it.
    assert db.property_value("SI-HAS", "cte") == 2.55


def test_the_loaded_database_carries_them_with_provenance(db):
    assert db.property_value("RII-SI-LI-293K", "density") == pytest.approx(2.329)
    assert db.property_value("RII-SI-LI-293K", "cte") == pytest.approx(2.55)
    assert db.property_value("RII-SI-LI-100K", "density") is None
    r = db.property_provenance("RII-CAF2-MALITSON", "cte")[0]
    assert r["data_type"] == mp.DATA_TYPE
    assert r["source_id"] == "TYDEX-CAF2-WEB-2026-11-13"
    assert "confirmed by EDMUND" in r["notes"] and "300 K" in r["notes"]
    src = db.get_source_row(r["source_id"])
    assert src["source_url"].startswith("https://") and src["access_date"]
    # Fused silica and crystal quartz share a family; neither gets values
    # that belong to only one of them.
    sio2 = db.glasses[db.glasses["glass_family"].str.startswith("Silicon dioxide")]
    assert all(db.property_value(g, "density") is None for g in sio2["glass_id"])
    s = db.summary_frame().set_index("glass_id")
    assert s.at["RII-GE-LI-293K", "density"] == pytest.approx(5.323)
    assert math.isnan(s.at["RII-AL2O3-MALITSON-O", "cte"])


def test_a_crystal_lens_gets_a_thermal_focus_shift_and_says_why(db):
    from glassmatch import lens
    rx = lens.from_dict(db, {"surfaces": [
        {"radius": 100, "thickness": 4, "glass": "RII-SI-LI-293K"},
        {"radius": None, "thickness": 0, "glass": None}]})
    a = lens.analyse(db, rx, band=(3000, 4000, 5000), t_c=40.0, mount_cte=23.6)
    th = a["thermal"]
    assert th["reason"] is None and th["focus_shift"] < 0
    assert any("vendor datasheet value" in n and "TYDEX-SI" in n
               for n in th["notes"])


def test_glass_detail_offers_the_measurements_a_fold_hid(db):
    """With one row per crystal, Glass Detail still reaches every
    room-temperature measurement of a listed crystal (and the others only
    when they are shown)."""
    from glassmatch_app.pages.glass_detail import with_other_measurements
    out = with_other_measurements(db, ["SCHOTT-N-BK7", "RII-SI-LI-293K"])
    assert out[:2] == ["SCHOTT-N-BK7", "RII-SI-LI-293K"]
    assert "RII-SI-FRANTA-300K" in out and "RII-SI-LI-100K" not in out
    assert len(out) == len(set(out))
    every = with_other_measurements(db, ["RII-SI-LI-293K"], all_temperatures=True)
    assert "RII-SI-LI-100K" in every
