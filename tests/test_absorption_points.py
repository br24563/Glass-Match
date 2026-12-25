"""Absorption coefficients measured at one wavelength (a laser line). A point is
shown with its sample and never stands for a band."""
import pandas as pd
import pytest

from glassmatch import material_properties as mp
from glassmatch.alternatives import Shared
from glassmatch.database import GlassDatabase

ZNSE = "Zinc selenide"
ABS = "absorption_coefficient"


@pytest.fixture(scope="module")
def db():
    return GlassDatabase.load()


def _row(value=0.003, confirmed=None, **kw):
    r = {"material": ZNSE, "property": ABS, "value": value, "unit": "1/cm",
         "wavelength_um": "10.6", "temperature": "not stated", "basis": "",
         "conditions": "CVD sample, laser calorimetry", "axis": "",
         "data_type": mp.DATA_TYPE, "source_id": "A", "confirmed_by": "B",
         "confirmed_value": value if confirmed is None else confirmed,
         "disputed": "", "notes": ""}
    r.update(kw)
    return r


def _problems(*rows):
    return "\n".join(mp.problems(pd.DataFrame(list(rows))))


def _znse(rows):
    glasses = pd.DataFrame([
        {"glass_id": g, "manufacturer_id": "RII", "glass_name": n,
         "glass_family": ZNSE, "optic_axis": "", "material_class": "crystal"}
        for g, n in (("BULK", "ZnSe"), ("FILM", "ZnSe (thin film)"))])
    d = GlassDatabase(glasses=glasses,
                      properties=pd.DataFrame(columns=["glass_id", "property",
                                                       "value", "data_type"]))
    mp.attach(d, pd.DataFrame(rows))
    return d


@pytest.mark.parametrize("row,message", [
    (_row(wavelength_um=""), "needs one wavelength in um"),
    (_row(wavelength_um="not stated"), "needs one wavelength in um"),
    (_row(wavelength_um="8-12"), "needs one wavelength in um"),
    (_row(unit="1/mm"), "must be in 1/cm"),
    (_row(value=-0.001), "must be positive"),
    (_row(temperature=""), "needs a temperature or 'not stated'"),
    (_row(conditions=""), "needs the sample and method"),
    (_row(0.003, 0.0049), "differ by more than 10%"),
])
def test_absorption_rules(row, message):
    assert message in _problems(row)


def test_sources_within_ten_percent_agree():
    assert _problems(_row(0.0030, 0.0032)) == ""
    assert _problems(_row(0.0030, 0.0049, disputed="yes")) == ""


def test_a_point_is_shown_with_its_wavelength_and_sample():
    d = _znse([_row()])
    (head, _), = mp.describe(d, "BULK")
    assert head.startswith("absorption coefficient at 10.6 um: 0.003 1/cm")
    assert "CVD sample, laser calorimetry" in head
    assert "temperature not stated" in head
    assert "one wavelength, not used over a band" in head
    assert mp.describe(d, "FILM") == []


def test_a_disputed_point_shows_both_values():
    d = _znse([_row(0.0030, 0.0049, disputed="yes")])
    (head, _), = mp.describe(d, "BULK")
    assert "0.003 1/cm" in head and "0.0049" in head
    assert "disputed" in head


def test_a_point_is_never_a_property_of_the_page():
    d = _znse([_row()])
    assert d.property_value("BULK", ABS) is None
    assert d.properties.empty


def test_the_shipped_points(db):
    for gid, both in (("RII-ZNS-DEBENHAM", ("0.24", "0.35")),
                      ("RII-ZNSE-CONNOLLY", ("0.0049", "0.003"))):
        heads = [h for h, _ in mp.describe(db, gid)
                 if h.startswith("absorption coefficient")]
        assert len(heads) == 1
        assert all(v in heads[0] for v in both)
        assert "at 10.6 um" in heads[0] and "CVD" in heads[0]
        assert "disputed" in heads[0]
    assert mp.describe(db, "RII-ZNS-AMOTCHKINA") == []


def test_a_shipped_point_does_not_answer_the_lwir_band(db):
    shared = Shared(db)
    for gid in ("RII-ZNS-DEBENHAM", "RII-ZNSE-CONNOLLY"):
        value, basis = shared.transmits(gid, (8000.0, 10000.0, 12000.0))
        if gid.startswith("RII-ZNS-"):
            assert value is None and basis.startswith("missing")
        else:   # other ZnSe pages' tabulated k answers it, as before
            assert "10.6" not in basis
