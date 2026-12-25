"""Crystal bulk properties transcribed from vendor datasheets: the rules
that keep hand-entered values trustworthy, and where they are attached."""
import math

import pandas as pd
import pytest

from glassmatch import material_properties as mp
from glassmatch import thermal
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
    # that belong to only one of them, and a page that says neither gets none.
    sio2 = db.glasses[db.glasses["glass_family"].str.startswith("Silicon dioxide")]
    by_form = {}
    for g in sio2["glass_id"]:
        form = mp.material_of(g, "Silicon dioxide (fused silica / quartz)")
        by_form.setdefault(form, set()).add(db.property_value(g, "density"))
    assert by_form[None] == {None}
    assert not (by_form["Fused silica"] & by_form["Crystalline quartz"]) - {None}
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


# ---------------------------------------------------------------- dn/dT


def _dndt(wl, value, confirmed=None, **kw):
    r = _row(material="Barium fluoride", property="dn_dt", value=value,
             unit="1e-6/K", confirmed_value=value if confirmed is None else confirmed,
             wavelength_um=wl, temperature="20 C", basis="absolute", disputed="")
    r.update(kw)
    return r


def _fluoride(rows):
    glasses = pd.DataFrame([
        {"glass_id": "BAF2", "manufacturer_id": "RII", "glass_name": "BaF2 (Foo)",
         "glass_family": "Barium fluoride", "optic_axis": ""},
        {"glass_id": "BAF2-80K", "manufacturer_id": "RII",
         "glass_name": "BaF2 (Foo, 80 K)", "glass_family": "Barium fluoride",
         "optic_axis": ""}])
    props = pd.DataFrame(columns=["glass_id", "property", "value", "unit",
                                  "reference_wavelength_nm", "data_type",
                                  "source_id", "notes"])
    db = GlassDatabase(glasses=glasses, properties=props)
    mp.attach(db, pd.DataFrame(rows))
    return db


def test_dndt_agreement_is_5_percent_or_half_a_unit_with_the_same_sign():
    assert mp.agrees("dn_dt", -11.0, -11.5)
    assert not mp.agrees("dn_dt", -11.3, -12.0)
    assert mp.agrees("dn_dt", 1.0, 1.4)            # 0.5e-6/K floor
    assert not mp.agrees("dn_dt", 0.2, -0.2)       # opposite signs


def test_dndt_and_dispute_rules():
    sources = pd.DataFrame({"source_id": ["A", "B"]})
    bad = pd.DataFrame([
        _dndt(0.6328, -16.0, -16.1, disputed="yes"),   # marked, but they agree
        _dndt(1.15, -16.0, -18.0),                     # disagree, not marked
        _dndt("", -16.0),                              # no wavelength
        _dndt(3.39, -16.0, temperature=""),            # no temperature
        _dndt(10.6, -16.0, basis="vacuum"),            # unknown basis
    ])
    found = "\n".join(mp.problems(bad, sources))
    for text in ("marked disputed but", "differ by more than", "needs a wavelength",
                 "needs a temperature", "basis must be"):
        assert text in found, text
    good = pd.DataFrame([_dndt(0.6328, -16.0), _dndt(1.15, -16.2),
                         _dndt(3.39, -16.0, -18.0, disputed="yes"),
                         _dndt("not stated", -15.0, temperature="not stated",
                               basis="not stated")])
    assert mp.problems(good, sources) == []


@pytest.mark.parametrize("conditions, ok", [
    ("273...373 K", False), ("-100...25 C", False), ("208...473 K", False),
    ("20...25 C", True), ("-30 to 70 C", True)])
def test_a_cte_range_must_lie_wholly_inside(conditions, ok):
    table = pd.DataFrame([_row(property="cte", value=18.0, confirmed_value=18.0,
                               conditions=conditions)])
    assert (mp.problems(table) == []) is ok


def test_disputed_values_are_shown_and_never_used():
    db = _fluoride([
        _row(material="Barium fluoride", value=4.83, confirmed_value=4.99,
             disputed="yes"),
        _dndt(3.39, -16.0, -18.0, disputed="yes")])
    assert db.property_value("BAF2", "density") is None
    assert thermal.dn_dt(db, "BAF2", 3390, 20, 40)["dn_dt"] is None
    text = "\n".join(f"{a}\n{b}" for a, b in mp.describe(db, "BAF2"))
    assert "disputed" in text and "4.83" in text and "4.99" in text
    assert "-16" in text and "-18" in text and "A" in text and "B" in text
    assert mp.describe(db, "BAF2-80K") == []


def test_dndt_is_given_at_a_stated_wavelength_or_between_two():
    db = _fluoride([_dndt(3.0, -16.0), _dndt(5.0, -15.0)])
    at = thermal.dn_dt(db, "BAF2", 3000, 20, 40)
    assert at["dn_dt"] == pytest.approx(-16.0) and "20 C" in at["method"]
    between = thermal.dn_dt(db, "BAF2", 4000, 20, 40)
    assert between["dn_dt"] == pytest.approx(-15.5)
    assert "interpolat" in between["method"] and "not a mean" in between["method"]
    for wl in (2000, 6000):                       # never outside
        assert thermal.dn_dt(db, "BAF2", wl, 20, 40)["dn_dt"] is None
    assert thermal.dn_dt(db, "BAF2", 3000, -40, 20)["dn_dt"] is None
    assert thermal.dn_dt(db, "BAF2-80K", 3000, 20, 40)["dn_dt"] is None


def test_dndt_is_not_interpolated_across_a_dispute_or_between_sources():
    db = _fluoride([_dndt(3.0, -16.0), _dndt(4.0, -12.0, -19.0, disputed="yes"),
                    _dndt(5.0, -15.0), _dndt(8.0, -14.0, source_id="C")])
    for wl in (3500, 4500, 6000):
        assert thermal.dn_dt(db, "BAF2", wl, 20, 40)["dn_dt"] is None


def test_dndt_with_unstated_conditions_is_only_shown():
    db = _fluoride([_dndt(3.0, -16.0, basis="not stated"),
                    _dndt(5.0, -15.0, temperature="not stated")])
    for wl in (3000, 5000):
        assert thermal.dn_dt(db, "BAF2", wl, 20, 40)["dn_dt"] is None
    assert len(mp.describe(db, "BAF2")) == 2


def test_dndt_converted_to_relative_is_labelled_calculated():
    db = _fluoride([_dndt(3.0, -16.0)])
    db.n_at = lambda gid, wl, *a, **k: (1.46, "catalog")
    r = thermal.dn_dt(db, "BAF2", 3000, 20, 40, absolute=False)
    assert r["dn_dt"] == pytest.approx(thermal.relative_dndt(-16.0, 1.46, 3.0))
    assert "calculated" in r["method"]


def test_summary_dndt_only_where_the_d_line_is_covered():
    db = _fluoride([_dndt(0.4579, -15.6), _dndt(0.6328, -16.0)])
    v = db.property_value("BAF2", "dn_dt_abs_d_20_40")
    assert v == pytest.approx(-15.6 - 0.4 * (0.5875618 - 0.4579) / 0.1749, abs=1e-3)
    row = db.property_provenance("BAF2", "dn_dt_abs_d_20_40")[0]
    assert row["data_type"] == "interpolated" and "20 C" in row["notes"]
    for rows in ([_dndt(1.15, -16.2), _dndt(3.39, -16.0)],
                 [_dndt(0.4579, -15.6), _dndt(1.15, -16.2),
                  _dndt(0.6328, -11.0, -13.0, disputed="yes")]):
        assert _fluoride(rows).property_value("BAF2", "dn_dt_abs_d_20_40") is None


def test_shipped_crystal_dndt_reaches_the_program(db, capsys):
    """NBS TN 993 (primary) and Li (confirming), transcribed."""
    r = thermal.dn_dt(db, "RII-BAF2-LI", 3390, 20, 40)
    assert r["dn_dt"] == pytest.approx(-15.9)
    assert thermal.dn_dt(db, "RII-CAF2-LI", 632.8, 20, 40)["dn_dt"] is None
    ge = thermal.dn_dt(db, "RII-GE-BURNETT", 4000, 20, 40)
    assert ge["dn_dt"] == pytest.approx(425, abs=1)
    from glassmatch import cli
    cli.main(["info", "RII-CAF2-MALITSON"])
    assert "disputed" in capsys.readouterr().out
