"""Makers' chalcogenide data sheets: the parsers (on small made-up sheets,
never the makers' files), what is stored, and how a dn/dT stated at one
temperature is used."""
import pandas as pd
import pytest

from glassmatch import thermal
from glassmatch.database import load_default_database
from glassmatch.importers import chalcogenides as ch


@pytest.fixture(scope="module")
def db():
    return load_default_database()


SCHOTT = """Compostion Aa10Bb90
Density 4.10 g/cm3
Thermal Expansion (20 – 100°C) 12.5 · 10–6/K
Specific Heat 0.33 J/(g · K)
Thermal Conductivity (25 °C) 0.24 W/(m · K)
Transition Temperature 300 °C
Hardness (Knoop) 1.41 GPa
Shear Modulus 8.9 GPa
Young’s Modulus 21.5 GPa
"""


def test_schott_sheet_values_units_and_expansion_range():
    p = ch.schott(SCHOTT)["properties"]
    assert p["density"][:2] == (4.10, "g/cm3")
    assert p["tg"][0] == 300.0 and "Transition Temperature" in p["tg"][2]
    assert p["knoop_hardness"][:2] == (141.0, "1e7 Pa")
    assert p["cte"][0] == 12.5 and "20 ... 100 C" in p["cte"][2]


def test_schott_transition_temperature_is_read_without_its_first_letter():
    p = ch.schott("ransition Temperature 197 °C\n")["properties"]
    assert p["tg"][0] == 197.0


def test_one_entry_the_makers_own_formula_contradicts_is_found():
    from glassmatch.spectra import zemax_n
    fit = {"formula": 2, "coefficients": [1.0, 0.0, 1.0, 0.1, 0.0, 0.0]}
    good = [(w, round(zemax_n(2, fit["coefficients"] + [0.0] * 4, w), 4))
            for w in (3.0, 4.0, 5.0, 8.0, 9.0, 10.0)]
    bad = good[:-1] + [(10.0, good[-1][1] - 0.003)]
    assert ch.contradicted(fit, bad) == [bad[-1]]
    assert ch.contradicted(fit, good) == []
    # Several entries off: the fit is at fault, not the table.
    assert ch.contradicted(fit, [(w, n + 0.003) for w, n in good]) == []


# Vitron's PDFs give text with blanks inside the numbers.
VITRON = """Index of Refraction (@ 20°C) λ [µm] n(λ)
1.00 - 1.50 2. 6000 2.00 2 .5500 10.00 2. 5000
Sellmeier - Formula (@ 20°C) A 3. 0000 B 1 2 . 5000 C 1 0.4 000 B 2 0 . 9000 C 2 30 . 0000
Thermo - Optical Coefficient (@ 20°C) λ [µm] dn/dT [K - 1 ]
λ TK 1.83 ∙ 10 - 1 3.4 67 . 9 ∙ 10 - 6 D 0 6 . 41 ∙ 10 - 5 7 .0 67 . 5 ∙ 10 - 6
E 0 1 . 94 ∙ 10 - 5 10.6 67 . 1 ∙ 10 - 6 Dispersion (@ 20°C)
Material Properties Composition Aa 33 Bb 1 2 Density 4. 41 g∙ cm - 3
Thermal Expansion (20°C – 100°C) 1 2.1 x 10 - 6 K - 1
Thermal Conductivity 0. 2 4 W∙ m - 1 ∙ K - 1 Transition Temperature 3 68 °C
Softening Point 445 °C Young’s Modulu s 2 1 . 5 GPa Modulus of Rupture 1 9 MPa
Shear Modulus 8. 9 GPa Hardness (Knoop ) similar IG6 GPa Chemical Properties"""


def test_vitron_numbers_are_read_through_the_blanks():
    s = ch.vitron(VITRON)
    assert s["index"] == [(1.5, 2.6), (2.0, 2.55), (10.0, 2.5)]     # "-" skipped
    assert s["fit"]["coefficients"] == pytest.approx([2.0, 0.0, 2.5, 0.16, 0.9, 900.0])
    assert s["dn_dt"] == [(3.4, 20.0, 20.0, "absolute", 67.9),
                          (7.0, 20.0, 20.0, "absolute", 67.5),
                          (10.6, 20.0, 20.0, "absolute", 67.1)]
    p = s["properties"]
    assert (p["cte"][0], p["tg"][0], p["density"][0]) == (12.1, 368.0, 4.41)
    assert "knoop_hardness" not in p           # "similar IG6" is not a value


AMI = """Glass Transition Temperature (Tg) 353 oC 667 oF
Density 4.43 gm/cm³ 276.6 lbs/ft3
Young’s Modulus (E) 21.2 GPa 3.07 x 10⁶ lbs /in²
a, K0 b, K1 c, L1 d, K2 e, L2 f, K3 g, L3
1 4.80 0.05 0.50 0.25 1.00 1488.9
Sellmeier Coefficients from RAL SOLVER
1.0000 2.59744 0.000166
10.0000 2.49701 0.000071
(25 to 150 C) = 12.5 ppm / oC
"""


def test_ami_dn_dt_without_a_basis_is_recorded_as_such():
    s = ch.ami(AMI)
    assert s["index"] == [(1.0, 2.59744), (10.0, 2.49701)]
    assert s["fit"]["coefficients"] == [4.8, 0.05, 0.5, 0.25, 1.0, 1488.9]
    assert s["dn_dt"][1] == (10.0, None, None, "not stated", 71.0)
    assert "71e-6/K at 10 um" in s["remark"] and "not stated" in s["remark"]
    assert s["properties"]["cte"][0] == 12.5


def test_ami_fit_is_checked_at_its_own_temperature():
    assert ch.ami_measured("1.0000 2.59776 2.59778 0.000016\n"
                           "4.0000 2.51379 2.51377 -0.000018\n"
                           "1.0000 2.59744 0.000166\n") == [(1.0, 2.59776), (4.0, 2.51379)]


def test_cdgm_expansion_column_is_found_with_its_unit():
    rows = [["glass type", "α20/120℃\n（10-7/K）", "α20/300℃(10-7/K)"],
            ["HWS99", 227, None], ["HWS98", None, 150]]
    assert ch.cdgm_expansion(rows) == {"HWS99": 22.7}


def test_reimporting_the_workbook_tables_keeps_other_makers_rows():
    from scripts.merge_dndt import other_sources
    old = pd.DataFrame({"glass_id": ["A", "B"], "source_id": ["CDGM-X", "NHG-X"]})
    assert list(other_sources(old, {"CDGM-X"})["glass_id"]) == ["B"]


def test_lens_model_names_a_cte_stated_over_another_range(db):
    from glassmatch import lens
    assert "20 ... 100 C" in lens.cte_basis(db, "VITRON-IG6")
    assert lens.cte_basis(db, "SCHOTT-N-BK7") is None


def test_lightpath_sheet_without_an_expansion_range_says_so():
    s = ch.lightpath_bd2("λ (µm) Index Absorption (cm-1)\n3 2.6266 0.01\n4 2.6210 0.01\n"
                         "Density 4.67 g/cm³\nHardness 150 knoop\nTg 278 °C\n"
                         "CTE 14 x 10-6 / °C\ndn/dT 91 x 10-6 / °C\n")
    assert s["index"] == [(3.0, 2.6266), (4.0, 2.621)]
    assert "range not stated" in s["properties"]["cte"][2]
    assert s["dn_dt"] == [] and "91e-6" in s["remark"]


def test_unparsable_bd6_properties_are_not_stored(db):
    s = ch.lightpath_bd6("$MO P;4 4P SOT\nWavelength (um)\n2 4 6\n2.82 2.79 2.78\n"
                         "Refractive index @ 20C\n")
    assert s["index"] == [(2.0, 2.82), (4.0, 2.79), (6.0, 2.78)]
    assert s["properties"] == {} and s["dn_dt"] == []
    assert db.property_value("LIGHTPATH-BD6", "tg") is None


NHG = [[None] * 12, [None] * 12, [None] * 12]
NHG[0][:12] = ["No.", "Type", "Compostion", "Mean Dispersion", None, "Dispersion Formula",
               None, "(-40～80)℃  Relative value dn/dt(×10-6/ ℃)", None,
               "Thermal Properties", None, "Mechanical Properties"]
NHG[1][:12] = [None, None, None, "n2", "n10.6", "A", "B", "3μm/\n3.39μm", "10μm",
               "Tg (℃)", "α-60/120℃            (10-7/K)", "ρ    (g/cm3)"]
NHG[2][:12] = [1, "IRG299", "#REF!", 2.6, 2.5, 2.51, 0.07, 67, None, 369, 123, 4.42]


def test_nhg_columns_are_found_by_header():
    (name, s), = ch.nhg(NHG).items()
    assert name == "IRG299" and s["composition"] is None
    assert s["index"] == [(2.0, 2.6), (10.6, 2.5)]
    assert s["dn_dt"] == [(3.0, -40.0, 80.0, "relative", 67.0)]
    p = s["properties"]
    assert (p["tg"][0], p["cte"][0], p["density"][0]) == (369.0, 12.3, 4.42)
    assert "-60 ... 120 C" in p["cte"][2]


def test_a_fit_is_only_kept_when_it_gives_the_makers_own_table():
    fit = {"formula": 2, "coefficients": [1.0, 0.0, 1.0, 0.1, 0.0, 0.0]}
    from glassmatch.spectra import zemax_n
    good = [(w, round(zemax_n(2, fit["coefficients"] + [0.0] * 4, w), 4))
            for w in (3.0, 4.0, 5.0, 8.0, 10.0)]
    assert ch.check_fit(fit, good)[0]
    assert not ch.check_fit(fit, [(w, n + 0.001) for w, n in good])[0]


def test_a_fit_that_only_fails_at_short_wavelengths_is_valid_above_them():
    from glassmatch.spectra import zemax_n
    fit = {"formula": 2, "coefficients": [1.0, 0.0, 1.0, 0.1, 0.0, 0.0]}
    t = [(w, round(zemax_n(2, fit["coefficients"] + [0.0] * 4, w), 4))
         for w in (0.7, 2.0, 3.0, 4.0, 5.0, 8.0, 10.0)]
    assert ch.reproduced(fit, t) == t
    assert ch.reproduced(fit, [(0.7, t[0][1] + 0.001)] + t[1:]) == t[1:]
    # Off at the long end: no span is claimed.
    assert ch.reproduced(fit, t[:-1] + [(10.0, t[-1][1] + 0.001)]) == []


def test_only_the_part_of_a_table_that_can_be_read_between_is_kept():
    """2.0 um is on the steep part: a straight line to 4 um would be off."""
    t = [(2.0, 2.820), (4.0, 2.794), (6.0, 2.788), (8.0, 2.783), (10.0, 2.778)]
    assert ch.readable_part(t) == t[1:]
    assert ch.readable_part(t[1:]) == t[1:]


# --- dn/dT stated at one temperature ---------------------------------------

def _point_db(db, rows):
    import copy
    g = copy.copy(db)
    g.__dict__ = {k: v for k, v in db.__dict__.items() if not k.startswith("_")}
    g.dn_dt_points = pd.DataFrame(rows, columns=[
        "glass_id", "wavelength_um", "temperature_c", "basis", "dn_dt", "unit",
        "source_id"])
    return g


def test_a_value_at_one_temperature_is_used_near_it_and_named_as_such(db):
    row = ["CDGM-HWS27", 10.0, 22.0, "absolute", -3.7, "1e-6/K", "S"]
    g = _point_db(db, [row])
    r = thermal.dn_dt(g, "CDGM-HWS27", 10000, 20, 40)
    assert r["dn_dt"] == pytest.approx(-3.7)
    assert "at 22 C" in r["method"] and "not a mean" in r["method"]
    assert thermal.dn_dt(g, "CDGM-HWS27", 10000, 20, 120)["dn_dt"] is None
    assert thermal.dn_dt(g, "CDGM-HWS27", 9000, 20, 40)["dn_dt"] is None
    assert thermal.stated_wavelengths_nm(g, "CDGM-HWS27") == [10000.0]


def test_a_value_without_basis_or_temperature_is_told_and_not_used(db):
    g = _point_db(db, [["CDGM-HWS27", 10.0, float("nan"), "not stated", 71.0,
                        "1e-6/K", "S"]])
    r = thermal.dn_dt(g, "CDGM-HWS27", 10000, 20, 40)
    assert r["dn_dt"] is None and "71e-6/K at 10 um" in r["reason"]


# --- the shipped data --------------------------------------------------------

SHEETS = ["SCHOTT-IRG22", "SCHOTT-IRG24", "SCHOTT-IRG25", "SCHOTT-IRG26",
          "SCHOTT-IRG27", "VITRON-IG5", "NHG-IRG206"]


@pytest.mark.parametrize("gid", SHEETS)
def test_glasses_with_a_sheet_have_in_band_dn_dt_and_tg(db, gid):
    for wl in (4000, 10000):
        assert thermal.dn_dt(db, gid, wl, 20, 40)["dn_dt"] is not None
    assert db.property_value(gid, "tg") is not None
    row = db.summary_frame().set_index("glass_id").loc[gid]
    assert row["dn_dt"] != row["dn_dt"]        # nothing at the d line


def test_new_makers_glasses_are_shown_and_their_index_is_their_own(db):
    tiers = db.data_tiers()
    for gid, wl, n in (("VITRON-IG6", 10000, 2.7781), ("NHG-IRG201", 10000, 2.4961),
                       ("AMI-AMTIR-1", 10000, 2.4970), ("AMI-AMTIR-8", 4000, 2.6174),
                       ("LIGHTPATH-BD-2", 10000, 2.6023), ("LIGHTPATH-BD6", 10000, 2.778)):
        assert tiers[gid] == "manufacturer"
        assert db.n_at(gid, wl)[0] == pytest.approx(n, abs=2e-4)


def test_schott_glasses_with_a_failed_fit_have_the_makers_table(db):
    """IRG 26 and 27: the .agf fit misses SCHOTT's own table, so neither had
    an index in the infrared."""
    assert db.n_at("SCHOTT-IRG26", 10000)[0] == pytest.approx(2.7781, abs=2e-4)
    assert db.n_at("SCHOTT-IRG27", 4000)[0] == pytest.approx(2.4169, abs=1e-4)
    # The sheet prints 2.3842 at 10 um; its own constants give 2.3873 there
    # and every other entry to 5e-5.
    assert db.n_at("SCHOTT-IRG27", 10000)[0] == pytest.approx(2.3873, abs=1e-4)


def test_as2s3_glasses_are_compared_across_makers_in_the_mwir(db):
    """Their dispersion there is too small for a four-decimal table."""
    from glassmatch import alternatives as alt
    from glassmatch import band
    mwir = band.PRESETS[next(k for k in band.PRESETS if k.startswith("MWIR"))]
    t = alt.find_alternatives(db, "SCHOTT-IRG27", band=mwir).table
    assert {"CDGM-HWS27", "NHG-IRG208"} <= set(t["glass_id"].head(4))


def test_the_makers_own_statement_of_equivalence_is_kept(db):
    from glassmatch import crossref
    assert "VITRON-IG5" in crossref.partners(db.equivalents, "LIGHTPATH-BD-2")


def test_mirror_entries_stay_as_they_were(db):
    tiers = db.data_tiers()
    for gid in ("INFRARED-AMTIR1", "INFRARED-AMTIR3", "UMICORE-GASIR1", "LIGHTPATH-BD1"):
        assert tiers[gid] == "unverified_mirror"
        assert db.get_glass_row(gid)["status"] == "standard"


def test_find_alternatives_compares_dn_dt_in_the_band(db):
    from glassmatch import alternatives as alt
    from glassmatch import band
    r = alt.find_alternatives(db, "SCHOTT-IRG26", band=band.PRESETS[
        next(k for k in band.PRESETS if k.startswith("LWIR"))])
    t = r.table.set_index("glass_id")
    assert abs(t.loc["VITRON-IG6", "d_dn_dt"]) < 1.0
