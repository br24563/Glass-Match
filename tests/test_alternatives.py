"""Finding alternatives to one material (glassmatch.alternatives)."""
import math
import os
from pathlib import Path

import pytest

from glassmatch import alternatives as alt
from glassmatch import band
from glassmatch.cli import main as cli
from glassmatch.database import load_default_database

LWIR = band.PRESETS["LWIR (8 / 10 / 12 um)"]


@pytest.fixture(scope="module")
def db():
    return load_default_database()


def _row(result, glass_id):
    hit = result.table[result.table["glass_id"] == glass_id]
    assert len(hit) == 1, f"{glass_id} not in {result.table['glass_id'].tolist()}"
    return hit.iloc[0]


# --- obsolete glasses -------------------------------------------------------

@pytest.mark.parametrize("old, new", [("SCHOTT-BK7", "SCHOTT-N-BK7"),
                                      ("SCHOTT-SK16", "SCHOTT-N-SK16")])
def test_an_obsolete_glass_gets_its_makers_successor_first(db, old, new):
    r = alt.find_alternatives(db, old)
    top = r.table[r.table["score"] == r.table["score"].max()]
    assert new in set(top["glass_id"])


def test_alternatives_are_never_obsolete_mirrored_or_the_glass_itself(db):
    r = alt.find_alternatives(db, "SCHOTT-BK7")
    s = db.summary_frame().set_index("glass_id").loc[r.table["glass_id"]]
    assert len(s) > 5
    assert not (s["status"] == "obsolete").any()
    assert not (s["data_tier"] == "unverified_mirror").any()
    assert "SCHOTT-BK7" not in s.index
    both = alt.find_alternatives(db, "SCHOTT-BK7", include_obsolete=True)
    assert "obsolete" in set(both.table["status"])


def test_same_maker_can_be_left_out(db):
    r = alt.find_alternatives(db, "SCHOTT-BK7", same_maker=False)
    assert len(r.table) and "SCHOTT" not in set(r.table["manufacturer_id"])


# --- what is compared -------------------------------------------------------

def test_only_index_and_dispersion_decide_what_is_listed(db):
    """N-SF6 is SF6 without lead: same n and V, 35 % lighter. It is listed,
    with the density difference flagged, not rejected for it."""
    row = _row(alt.find_alternatives(db, "SCHOTT-SF6"), "SCHOTT-N-SF6")
    assert row["within_limits"]
    assert row["d_density"] < -1
    assert "density" in row["differs"]


def test_deltas_are_alternative_minus_original(db):
    s = db.summary_frame().set_index("glass_id")
    row = _row(alt.find_alternatives(db, "SCHOTT-N-BK7"), "OHARA-S-BSL7")
    for delta, col in (("d_n", "nd"), ("d_v", "vd"), ("d_density", "density"),
                       ("d_dn_dt", "dn_dt")):
        want = s.loc["OHARA-S-BSL7", col] - s.loc["SCHOTT-N-BK7", col]
        assert row[delta] == pytest.approx(want, abs=1e-9)


def test_partial_dispersion_dndt_and_transmission_are_compared(db):
    row = _row(alt.find_alternatives(db, "SCHOTT-N-BK7"), "OHARA-S-BSL7")
    assert all(math.isfinite(row[c]) for c in ("d_p", "d_dn_dt", "d_transmission"))
    assert row["n_compared"] == len(alt.PROPERTIES)
    assert row["not_compared"] == ""


def test_transmission_only_counts_against_a_worse_material():
    assert alt.closeness("transmission", +20.0, 5.0) == 1.0
    assert alt.closeness("transmission", -2.5, 5.0) == pytest.approx(0.5)
    assert alt.closeness("transmission", -9.0, 5.0) == 0.0
    assert alt.closeness("density", +0.3, 0.15) == 0.0


def test_missing_properties_are_listed_and_never_scored(db):
    r = alt.find_alternatives(db, "SCHOTT-IRG24", band=LWIR)
    lim = r.limits
    for _, row in r.table.iterrows():
        num = den = n = 0
        for prop, (_label, weight) in alt.PROPERTIES.items():
            d = row[f"d_{prop}"]
            if d != d:
                continue
            num += weight * alt.closeness(prop, d, lim[prop])
            den += weight
            n += 1
        assert row["score"] == pytest.approx(100 * num / den, abs=0.051)
        assert row["n_compared"] == n
        assert (row["not_compared"] == "") == (n == len(alt.PROPERTIES))


def test_maker_cross_references_are_named_with_their_source(db):
    r = alt.find_alternatives(db, "HIKARI-J-BAF10")
    assert "HIKARI" in _row(r, "SCHOTT-N-BAF10")["cross_reference"]
    assert (r.table["cross_reference"] == "").any()


# --- limits -----------------------------------------------------------------

def test_nearest_outside_the_limits_is_flagged_never_passed_off(db):
    """Nothing within the limits: the nearest few are shown as outside."""
    r = alt.find_alternatives(db, "OHARA-S-FPL53", limits={"n": 4e-4, "v": 0.2})
    assert len(r.table) and not r.table["within_limits"].any()
    assert "nothing is inside" in r.reason
    assert len(r.table) <= alt.MIN_SHOWN
    assert (r.table["d_n"].abs() <= alt.OUTSIDE_FACTOR * 4e-4 + 1e-12).all()
    assert (r.table["d_v"].abs() <= alt.OUTSIDE_FACTOR * 0.2 + 1e-12).all()


def test_a_short_list_is_topped_up_with_the_nearest_after_those_inside(db):
    """Sapphire has one alternative inside the MWIR limits (spinel)."""
    r = alt.find_alternatives(db, "RII-AL2O3-MALITSON",
                              band=band.PRESETS["MWIR (3 / 4 / 5 um)"])
    inside = r.table["within_limits"].tolist()
    assert inside[0] and len(inside) == alt.MIN_SHOWN
    assert inside == sorted(inside, reverse=True)


def test_an_ir_material_far_from_all_others_still_gets_its_nearest(db):
    """Nothing is close to germanium (n 4.0) - said, not left blank."""
    r = alt.find_alternatives(db, "RII-GE-BURNETT", band=LWIR)
    assert len(r.table) == alt.MIN_SHOWN and not r.table["within_limits"].any()
    assert r.table["differs"].str.contains("index").all()


def test_within_limits_means_the_stated_limits(db):
    t = alt.find_alternatives(db, "SCHOTT-N-BK7", limits={"n": 0.002, "v": 1.0}).table
    inside = t[t["within_limits"]]
    assert len(inside)
    assert (inside["d_n"].abs() <= 0.002).all() and (inside["d_v"].abs() <= 1.0).all()


def test_unknown_limit_and_unknown_glass_are_refused(db):
    with pytest.raises(ValueError, match="colour"):
        alt.find_alternatives(db, "SCHOTT-N-BK7", limits={"colour": 1})
    with pytest.raises(LookupError):
        alt.find_alternatives(db, "SCHOTT-NO-SUCH")


# --- IR materials and crystals ----------------------------------------------

def test_chalcogenides_match_across_makers_in_the_lwir(db):
    """SCHOTT IRG 24, Vitron IG4, NHG IRG207 and CDGM HWS5 are all the
    Ge10As40Se50 class: the other three come before everything else."""
    r = alt.find_alternatives(db, "SCHOTT-IRG24", band=LWIR)
    assert set(r.table["glass_id"].iloc[:3]) == {
        "VITRON-IG4", "NHG-IRG207", "CDGM-HWS5"}
    row = r.table.set_index("glass_id").loc["CDGM-HWS5"]
    bt = band.band_table(db, LWIR).set_index("glass_id")
    assert row["d_n"] == pytest.approx(
        bt.loc["CDGM-HWS5", "n_mid"] - bt.loc["SCHOTT-IRG24", "n_mid"])


def test_the_band_is_chosen_from_the_material_and_stated(db):
    assert alt.find_alternatives(db, "SCHOTT-N-BK7").triad is None
    ir = alt.find_alternatives(db, "SCHOTT-IRG24")
    assert ir.triad is not None and ir.triad[1] >= 4000
    assert "um" in ir.band_label


def test_a_crystal_is_one_alternative_and_never_its_own(db):
    r = alt.find_alternatives(db, "RII-ZNSE-CONNOLLY", band=LWIR,
                              limits={"n": 3.0, "v": 1e5})
    keys = band.material_keys(db)
    mats = [keys[g] for g in r.table["glass_id"]]
    assert keys["RII-ZNSE-CONNOLLY"] not in mats
    assert len(mats) == len(set(mats))
    assert any(m.startswith("RII:") for m in mats)


def test_one_ray_or_off_room_temperature_pages_are_not_alternatives(db):
    r = alt.find_alternatives(db, "RII-ZNSE-CONNOLLY", band=LWIR,
                              limits={"n": 5.0, "v": 1e5})
    g = db.glasses.set_index("glass_id").loc[r.table["glass_id"]]
    assert not g["optic_axis"].isin(["o", "e"]).any()
    assert all(band.at_room_temperature(n) for n in g["glass_name"])


def test_a_crystal_is_offered_for_a_visible_glass(db):
    """CaF2 has no catalog n_d; its measured index gives n and V here."""
    r = alt.find_alternatives(db, "OHARA-S-FPL53")
    keys = band.material_keys(db)
    caf2 = r.table[[keys[g] == keys["RII-CAF2-MALITSON"] for g in r.table["glass_id"]]]
    assert len(caf2) == 1
    assert "catalog" not in caf2["n_basis"].iloc[0]


def test_a_band_the_material_has_no_index_in_is_explained(db):
    r = alt.find_alternatives(db, "SCHOTT-BK7", band=LWIR)
    assert r.table.empty
    assert "8/10/12 um" in r.reason and "Visible" in r.reason


def test_measurements_that_disagree_give_no_transmission():
    v, why = alt.combine_measurements({"A": 98.0, "B": 95.0})
    assert v == 95.0 and "95" in why and "98" in why
    v, why = alt.combine_measurements({"A": 98.0, "B": 40.0})
    assert v is None and "disagree" in why
    assert alt.combine_measurements({"A": None})[0] is None


# --- command line -----------------------------------------------------------

def test_cli_alternatives(capsys, tmp_path):
    out = tmp_path / "alt.csv"
    assert cli(["alternatives", "BK7", "--maker", "SCHOTT", "--top", "5"]) == 0
    text = capsys.readouterr().out
    assert "obsolete" in text and "SCHOTT-N-BK7" in text
    assert cli(["alternatives", "IRG24", "--band", "LWIR", "--csv", str(out)]) == 0
    assert "CDGM-HWS5" in out.read_text(encoding="utf-8")
    assert "8/10/12 um" in capsys.readouterr().out


def test_cli_alternatives_says_why_there_are_none(capsys):
    assert cli(["alternatives", "SCHOTT-BK7", "--band", "LWIR"]) == 1
    assert "no index" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="unknown band"):
        cli(["alternatives", "SCHOTT-BK7", "--band", "XRAY"])


# --- app --------------------------------------------------------------------

def test_app_finds_alternatives_to_an_obsolete_glass():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    path = Path(__file__).resolve().parents[1] / "app.py"
    os.chdir(path.parent)
    app = AppTest.from_file(str(path), default_timeout=600).run()
    assert "Find Alternatives" in [t.label for t in app.tabs]
    app.selectbox(key="alt_glass").set_value("SCHOTT-BK7").run()
    assert not app.exception, [str(e.value) for e in app.exception]
    tables = [d.value for d in app.dataframe if "closeness" in d.value.columns]
    assert any("N-BK7" in set(t["glass"]) for t in tables)
