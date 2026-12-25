"""Goals for better chemical durability and easier supply. Classes are
compared only where the makers use the same test, and supply only where two
statements mean the same; everything else is unknown and says so."""
import os
from pathlib import Path

import pandas as pd
import pytest

from glassmatch import durability as dur
from glassmatch import goals as gm_goals
from glassmatch import material_list as ml
from glassmatch import supply
from glassmatch.alternatives import find_alternatives
from glassmatch.cli import main as cli
from glassmatch.database import load_default_database

NEW = ("acid-resistant", "alkali-resistant", "climate-resistant",
       "stain-resistant", "easier-supply")


@pytest.fixture(scope="module")
def db():
    return load_default_database()


@pytest.fixture(scope="module")
def grades(db):
    return dur.grades(db)


def _acid(**classes):
    """{method: grade} from classes given as ISO 8424 / JOGIS 06 / ... ."""
    names = {"iso": "ISO 8424", "jogis": "JOGIS 06 acid", "gb": "GB/T 17129 acid",
             "hikari": "HIKARI AR(S)"}
    return {names[k]: dur.grade(names[k], v) for k, v in classes.items()}


def _supply(**row):
    return supply.grades({"data_tier": "manufacturer", **row})


def _row(result, gid):
    return result.table[result.table["glass_id"] == gid].iloc[0]


# --- which test each maker uses ---------------------------------------------

def test_every_use_names_a_known_method_and_its_source():
    seen = set()
    for u in dur.USES:
        assert u.method in dur.METHODS
        assert u.evidence and dur.SOURCES[u.evidence].startswith(("http", "SCHOTT",
                                                                  "CDGM", "HOYA"))
        for s in u.source_ids:
            assert (s, u.prop) not in seen, "one column, one method"
            seen.add((s, u.prop))
    assert {m.attack for m in dur.METHODS.values()} == {
        "acid", "alkali", "climate", "stain"}


def test_every_use_finds_its_classes(db):
    """A renamed source would otherwise turn its classes into unknowns."""
    have = set(zip(db.properties["source_id"], db.properties["property"]))
    assert {(s, u.prop) for u in dur.USES for s in u.source_ids} <= have


def test_the_same_property_name_can_be_another_test(grades):
    """The .agf 'climate' slot: ISO/WD 13384 at SCHOTT, OHARA's own surface
    test, JOGIS 07 at SUMITA, and at HOYA the powder test in water."""
    assert set(grades["SCHOTT-N-SF6"]["climate"]) == {"ISO/WD 13384"}
    assert "OHARA W(S)" in grades["OHARA-S-TIH6"]["climate"]
    assert set(grades["SUMITA-K-BK7"]["climate"]) == {"JOGIS 07"}
    assert set(grades["HOYA-FD60-W"]["climate"]) == {"JOGIS 06 water"}
    assert set(grades["CDGM-H-K9L"]["climate"]) == {"CDGM CR", "GB/T 17129 water"}


def test_a_source_not_in_the_table_is_never_compared(db, grades):
    """Mirrors of unknown date, and the 2019 NIKON file: nobody says which
    test their classes come from."""
    p = db.properties
    assert ((p["glass_id"] == "ARCHER-K-VC79M")
            & (p["property"] == "climate_resistance")).any()
    assert not grades.get("ARCHER-K-VC79M")


# --- reading classes --------------------------------------------------------

def test_acid_classes_are_in_the_order_of_iso_8424():
    order = [1, 1.2, 2, 2.4, 3, 4, 5, 5.4, 51, 51.3, 52, 52.2, 52.3, 53, 53.4]
    for better, worse in zip(order, order[1:]):
        assert gm_goals.gain("acid-resistant", _acid(iso=worse), _acid(iso=better)) > 0
        assert gm_goals.gain("acid-resistant", _acid(iso=better), _acid(iso=worse)) < 0


def test_the_gain_is_in_classes_and_the_second_digit_is_less_than_one():
    def gain(a, b):
        return gm_goals.gain("acid-resistant", _acid(iso=a), _acid(iso=b))
    assert gain(51, 5) == 1             # next to each other, not 46 apart
    assert gain(52.0, 51.4) == 1        # the class decides ...
    assert 0 < gain(52.3, 52.0) < 1     # ... then the change of the surface
    assert gain(2.2, 2.2) == 0


def test_a_class_the_standard_does_not_have_is_unknown():
    for bad in (0, 6, 50, 54, 1.7, 2.25, -1, 1999, float("nan"), "n/a", None):
        assert dur.grade("ISO 8424", bad) is None, bad
    assert dur.grade("ISO 9689", 4.3) and dur.grade("ISO 9689", 5) is None
    assert dur.grade("JOGIS 06 acid", 6) and dur.grade("JOGIS 06 acid", 2.3) is None
    assert dur.grade("SCHOTT FR", 0) and dur.grade("HOYA T_blue", 0) is None


def test_no_second_digit_is_not_a_zero(grades):
    """HIKARI prints phosphate classes without one; SCHOTT's 2 is 2.0."""
    hikari = dur.grade("ISO 9689", 2, digit=False)
    schott = dur.grade("ISO 9689", 2.3)
    for a, b in ((hikari, schott), (schott, hikari)):
        assert gm_goals.gain("alkali-resistant", {"ISO 9689": a}, {"ISO 9689": b}) == 0
    assert grades["HIKARI-J-BK7A"]["alkali"]["ISO 9689"].change is None
    assert grades["SCHOTT-N-SF6"]["alkali"]["ISO 9689"].change == 0


def test_a_range_of_classes_is_better_only_when_all_of_it_is():
    def grade(lo, hi):
        return {"OHARA W(S)": dur.grade("OHARA W(S)", lo, upto=hi)}

    def gain(a, b):
        return gm_goals.gain("climate-resistant", a, b)
    assert gain(grade(3, 4), grade(1, 2)) == 1
    assert gain(grade(1, 2), grade(3, 4)) == -1
    unknown = gain(grade(1, 2), grade(1, 1))
    assert unknown != unknown


# --- comparing two materials ------------------------------------------------

def test_different_methods_are_unknown_not_a_pass_nor_a_failure():
    want = gm_goals.parse(["acid-resistant"])
    for a, b in ((53.3, 1), (1, 6)):
        state = gm_goals.state(want, {"acid": _acid(iso=a)}, {"acid": _acid(jogis=b)})
        assert state.startswith("unknown: acid resistance")
        assert "ISO 8424" in state and "JOGIS 06" in state
    # The limits are alike, but the standards are not the same one.
    alike = gm_goals.gain("acid-resistant", _acid(jogis=5), _acid(gb=1))
    assert alike != alike


def test_a_missing_class_is_unknown():
    want = gm_goals.parse(["acid-resistant"])
    state = gm_goals.state(want, {"acid": _acid(iso=52.3)}, {"acid": {}})
    assert state.startswith("unknown: acid resistance") and "no class" in state


def test_with_two_tests_in_common_neither_may_get_worse():
    def gain(a, b):
        return gm_goals.gain("acid-resistant", _acid(**a), _acid(**b))
    assert gain(dict(iso=3, jogis=4), dict(iso=1, jogis=4)) == 2
    assert gain(dict(iso=3, jogis=4), dict(iso=1, jogis=5)) == -1
    # The test only one of them has says nothing.
    assert gain(dict(iso=3, jogis=1), dict(iso=1, gb=6)) == 2


# --- supply -----------------------------------------------------------------

def _easier(a, b):
    return gm_goals.gain("easier-supply", a, b)


def test_supply_order_of_each_scale():
    for maker, scale in (("CDGM", ["MA", "A", "B", "C", "D"]),
                         ("HIKARI", ["A", "B", "C", "D"]),
                         ("SUMITA", ["A", "B", "C"])):
        steps = [_supply(manufacturer_id=maker, status="standard",
                         production_frequency=f) for f in scale]
        for i, a in enumerate(steps):
            assert [_easier(a, b) for b in steps] == [i - j for j in range(len(scale))]


def test_still_made_is_easier_than_no_longer_made_at_any_maker():
    gone = _supply(manufacturer_id="CDGM", status="obsolete", production_frequency="A")
    made = _supply(manufacturer_id="HOYA", status="special")
    assert _easier(gone, made) == 1 and _easier(made, gone) == -1


def test_on_request_and_in_stock_are_compared_at_the_maker_that_defines_them():
    asked = _supply(manufacturer_id="SCHOTT", status="inquiry")
    stock = _supply(manufacturer_id="SCHOTT", status="preferred")
    assert _easier(asked, stock) == 1 and _easier(stock, asked) == -1
    # "preferred" is a flag each maker sets by its own rule.
    for other in (_supply(manufacturer_id="CDGM", status="preferred",
                          production_frequency="D"),
                  _supply(manufacturer_id="HOYA", status="preferred")):
        g = _easier(asked, other)
        assert g != g


def test_statements_that_do_not_mean_the_same_are_unknown():
    cdgm = _supply(manufacturer_id="CDGM", status="standard", production_frequency="D")
    for other in (
            _supply(manufacturer_id="HIKARI", status="standard",
                    production_frequency="A"),
            _supply(manufacturer_id="CDGM", status="preferred",
                    production_frequency="NEW"),
            _supply(manufacturer_id="CDGM", status="preferred"),
            _supply(manufacturer_id="CDGM", status="standard",
                    data_tier="unverified_mirror"),
            _supply(manufacturer_id="RII", status="standard", data_tier="literature")):
        g = _easier(cdgm, other)
        assert g != g
        assert gm_goals.state({"easier-supply": 1}, {"supply": cdgm},
                              {"supply": other}).startswith("unknown: supply")


def test_sumita_frequency_only_within_sumita_and_only_if_stated():
    rare = _supply(manufacturer_id="SUMITA", status="standard", production_frequency="C")
    often = _supply(manufacturer_id="SUMITA", status="standard", production_frequency="A")
    assert _easier(rare, often) == 2
    for other in (
            _supply(manufacturer_id="HIKARI", status="standard",
                    production_frequency="A"),
            _supply(manufacturer_id="SUMITA", status="standard"),
            _supply(manufacturer_id="SUMITA", status="standard",
                    production_frequency="D")):         # SUMITA has no D
        g = _easier(rare, other)
        assert g != g


def test_a_price_is_not_supply():
    dear = _supply(manufacturer_id="SCHOTT", status="preferred", relative_cost=30)
    cheap = _supply(manufacturer_id="SCHOTT", status="preferred", relative_cost=1)
    assert _easier(dear, cheap) == 0


# --- searching --------------------------------------------------------------

def test_better_in_the_same_test_is_met_with_the_classes_and_the_method(db):
    r = find_alternatives(db, "SCHOTT-BK7", goals=["climate-resistant"])
    row = _row(r, "SCHOTT-N-BK7")
    assert row["goals"] == "met" and row["gain_climate-resistant"] == 1
    assert "2 to 1 (ISO/WD 13384)" in row["gains"]
    # HOYA's BSC7 is tested in another way: listed, as unknown, after those.
    other = _row(r, "HOYA-BSC7")
    assert other["goals"].startswith("unknown: climate") and not other["best_trade_off"]
    states = (r.table["goals"] == "met").tolist()
    assert states == sorted(states, reverse=True)


def test_what_gets_worse_is_shown_by_kind_of_attack(db):
    """Some alternative to N-KZFS4 resists acid better and alkali worse."""
    met = find_alternatives(db, "SCHOTT-N-KZFS4", limits={"n": 0.05, "v": 10},
                            goals=["acid-resistant"]).table
    met = met[met["goals"] == "met"]
    assert len(met)
    worse = met[met["trade_offs"].str.contains("alkali resistance")]
    assert len(worse) and worse["trade_offs"].str.contains("ISO").all()
    assert not met["trade_offs"].str.contains("acid resistance").any()


def test_an_attack_that_cannot_be_compared_is_named(db):
    row = _row(find_alternatives(db, "SCHOTT-BK7", goals=["climate-resistant"]),
               "HOYA-BSC7")
    assert "stain resistance (tests differ" in row["not_compared"]
    assert "climate" not in row["not_compared"]         # said under goals


def test_an_original_that_cannot_be_improved_on_says_why(db):
    best = find_alternatives(db, "SCHOTT-N-BK7", goals=["acid-resistant"])
    assert best.table.empty and "best class" in best.reason
    assert [s.kind for s in best.suggestions] == ["drop goal"]
    none = find_alternatives(db, "RII-GE-BURNETT", goals=["acid-resistant"])
    assert none.table.empty and "no value for acid resistance" in none.reason
    made = find_alternatives(db, "SCHOTT-N-BK7", goals=["easier-supply"])
    assert made.table.empty and "supply" in made.reason


def test_easier_supply_for_an_obsolete_glass_and_within_cdgm(db):
    r = find_alternatives(db, "SCHOTT-BK7", goals=["easier-supply"])
    assert _row(r, "SCHOTT-N-BK7")["goals"] == "met"
    assert "no longer made" in _row(r, "SCHOTT-N-BK7")["gains"]
    g = db.glasses.set_index("glass_id")
    for gid in g.index[(g["production_frequency"] == "D") & (g["status"] == "preferred")]:
        t = find_alternatives(db, gid, goals=["easier-supply"]).table
        met = t[t["goals"] == "met"] if len(t) else t
        if len(met):
            assert set(met["manufacturer_id"]) == {"CDGM"}
            assert met["gains"].str.contains("melt frequency D to").all()
            return
    pytest.fail("no CDGM glass melted rarely has one melted more often")


def test_the_old_goals_answer_as_before(db):
    """The new properties are neither gains nor trade-offs, nor named as not
    compared, unless one of them is asked for."""
    t = find_alternatives(db, "SCHOTT-N-SF6", goals=["cheaper"]).table
    for column in ("trade_offs", "gains", "not_compared"):
        assert not t[column].str.contains("resistance|supply").any()


def test_a_list_and_single_searches_agree(db):
    names = ["SCHOTT-BK7", "SCHOTT-N-KZFS4", "CDGM-H-K9L", "HOYA-BSC7", "OHARA-S-BSM16"]
    for goal in NEW:
        answer = ml.find_for_list(db, ml.read_text("\n".join(names)), goals=[goal])
        assert len(answer.found) == len(names)
        for f in answer.found:
            one = find_alternatives(db, f.glass_id, goals=[goal])
            pd.testing.assert_frame_equal(f.result.table, one.table)
            assert f.result.reason == one.reason
            assert [s.text for s in f.result.suggestions] == [
                s.text for s in one.suggestions]


def test_the_list_csv_carries_classes_and_methods(db):
    answer = ml.find_for_list(db, ml.read_text("SCHOTT-BK7"),
                              goals=["climate-resistant"])
    t = ml.everything(answer)
    assert t["gains"].fillna("").str.contains("ISO/WD 13384").any()
    assert t["goals"].fillna("").str.contains("tests differ").any()
    # A test that differs is not a lack of data, and the heading says so.
    assert "not compared" in t and "not compared (no data)" not in t
    old = ml.everything(ml.find_for_list(db, ml.read_text("SCHOTT-BK7"),
                                         goals=["lighter"]))
    assert "not compared (no data)" in old


def test_a_smaller_improvement_is_suggested_in_whole_classes(db):
    r = find_alternatives(db, "SCHOTT-N-SK16", goals={"acid-resistant": 7})
    s = next(s for s in r.suggestions if s.kind == "goal")
    step = s.settings["goals"]["acid-resistant"]
    assert step == int(step) and 1 <= step < 7
    assert "class" in s.text and "a acid" not in s.text
    again = find_alternatives(db, "SCHOTT-N-SK16", **s.settings).table
    assert set(s.closest) <= set(again.loc[again["goals"] == "met", "glass_id"])


# --- command line and app ---------------------------------------------------

def test_cli_but_durable_and_easier_to_get(capsys):
    assert cli(["alternatives", "BK7", "--maker", "SCHOTT", "--but",
                "climate-resistant", "easier-supply"]) == 0
    out = capsys.readouterr().out
    assert "SCHOTT-N-BK7" in out and "ISO/WD 13384" in out
    assert "lower class resists better" in out      # what a class means
    assert "not availability" in out                # what supply means


def test_cli_help_names_every_goal(capsys):
    with pytest.raises(SystemExit):
        cli(["alternatives", "--help"])
    out = capsys.readouterr().out.replace("\n", " ")
    for goal in gm_goals.GOALS:
        assert goal in "".join(out.split()) or goal in out


def test_app_offers_the_new_goals():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    path = Path(__file__).resolve().parents[1] / "app.py"
    os.chdir(path.parent)
    app = AppTest.from_file(str(path), default_timeout=600).run()
    assert set(NEW) <= set(gm_goals.LABELS)
    app.selectbox(key="alt_glass").set_value("SCHOTT-BK7")
    app.multiselect(key="alt_goals").set_value(["climate-resistant"]).run()
    assert not app.exception, [str(e.value) for e in app.exception]
    t = next(d.value for d in app.dataframe if "trade_offs" in d.value.columns)
    assert t["gains"].str.contains("ISO/WD 13384").any()
    assert any("lower class resists better" in c.value for c in app.caption)


def test_less_than_a_class_can_be_asked_of_a_glass_in_the_best_class(db):
    """SR 1.2 is in the best class, but 1.0 changes the surface less."""
    r = find_alternatives(db, "OHARA-BAH32", goals={"acid-resistant": 0.1},
                          limits={"n": 0.1, "v": 20.0})
    assert "best class" not in r.reason
    met = r.table[r.table["goals"] == "met"]
    assert len(met) and met["gains"].str.contains("1.2 to 1 ", regex=False).any()
    whole = find_alternatives(db, "OHARA-BAH32", goals=["acid-resistant"])
    assert "is in the best class" in whole.reason
