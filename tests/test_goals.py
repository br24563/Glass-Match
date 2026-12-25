"""'Like N-SF6 but lighter': alternatives that must improve on something."""
import os
from pathlib import Path

import pytest

from glassmatch import band
from glassmatch import goals as gm_goals
from glassmatch.alternatives import find_alternatives
from glassmatch.cli import main as cli
from glassmatch.database import load_default_database


@pytest.fixture(scope="module")
def db():
    return load_default_database()


@pytest.fixture(scope="module")
def summary(db):
    return db.summary_frame().set_index("glass_id")


def _met(result):
    return result.table[result.table["goals"] == "met"]


# --- the arithmetic ---------------------------------------------------------

def test_gain_is_positive_for_an_improvement():
    assert gm_goals.gain("lighter", 3.4, 3.0) == pytest.approx(0.4)
    assert gm_goals.gain("clearer", 95.0, 98.0) == pytest.approx(3.0)
    # dn/dT is wanted small, whatever its sign: -6 -> +5 is 1 better.
    assert gm_goals.gain("low-dndt", -6.0, 5.0) == pytest.approx(1.0)
    assert gm_goals.gain("low-dndt", 1.0, -4.0) == pytest.approx(-3.0)
    unknown = gm_goals.gain("cheaper", float("nan"), 2.0)
    assert unknown != unknown


def test_best_trade_offs_are_those_nothing_else_beats():
    #        gain, closeness
    rows = [(1.0, 90.0), (2.0, 80.0), (0.5, 85.0), (2.0, 80.0), (3.0, 10.0)]
    assert gm_goals.best_trade_offs(rows) == [True, True, False, True, True]


def test_goals_are_checked():
    assert gm_goals.parse(["lighter", "uv=5"]) == {
        "lighter": gm_goals.GOALS["lighter"].step, "uv": 5.0}
    for bad in (["prettier"], ["lighter=x"], ["lighter=-1"]):
        with pytest.raises(ValueError):
            gm_goals.parse(bad)


# --- what is listed ---------------------------------------------------------

def test_like_n_sf6_but_lighter(db, summary):
    r = find_alternatives(db, "SCHOTT-N-SF6", goals=["lighter"])
    met = _met(r)
    assert len(met) > 1
    step = gm_goals.GOALS["lighter"].step
    for g in met["glass_id"]:
        assert (summary.loc["SCHOTT-N-SF6", "density"]
                - summary.loc[g, "density"]) >= step - 1e-9
    # The same glass in another grade is close, but no lighter.
    assert "SCHOTT-N-SF6HT" not in set(r.table["glass_id"])
    assert r.hidden["goal"] > 0


def test_the_improvement_asked_for_is_the_least_accepted(db):
    all_ = _met(find_alternatives(db, "SCHOTT-N-SF6", goals=["lighter"]))
    much = _met(find_alternatives(db, "SCHOTT-N-SF6", goals={"lighter": 0.15}))
    assert 0 < len(much) < len(all_)
    assert (much["gain_lighter"] >= 0.15 - 1e-9).all()


def test_several_goals_must_all_be_met(db):
    r = find_alternatives(db, "SCHOTT-N-SF6", goals=["cheaper", "uv"])
    met = _met(r)
    assert "SCHOTT-SF6HT" in set(met["glass_id"])      # 2.6 v 3.4, 382 v 398 nm
    for name in ("cheaper", "uv"):
        assert (met[f"gain_{name}"] >= gm_goals.GOALS[name].step - 1e-9).all()


def test_no_data_for_a_goal_is_unknown_and_listed_after(db):
    """HOYA publishes no relative cost: not cheaper, not dearer - unknown."""
    r = find_alternatives(db, "SCHOTT-N-SF6", goals=["cheaper"])
    row = r.table[r.table["glass_id"] == "HOYA-FD60-W"].iloc[0]
    assert row["goals"] == "unknown: relative cost"
    assert not row["best_trade_off"]
    states = (r.table["goals"] == "met").tolist()
    assert states[0] and states == sorted(states, reverse=True)


def test_a_list_of_only_unknowns_is_still_a_list(db_without_csi_density):
    db = db_without_csi_density
    r = find_alternatives(db, "SCHOTT-N-SF6", limits={"n": 0.03, "v": 8.0},
                          goals={"lighter": 0.5})
    assert len(r.table) and set(r.table["goals"]) == {"unknown: density"}
    assert not r.table["best_trade_off"].any()


def test_an_original_without_the_property_cannot_be_improved_on(db):
    r = find_alternatives(db, "HOYA-FD60-W", goals=["cheaper"])
    assert r.table.empty
    assert "relative cost" in r.reason


def test_goals_work_in_an_ir_band(db):
    r = find_alternatives(db, "RII-GE-BURNETT", goals=["lighter"],
                          band=band.PRESETS["LWIR (8 / 10 / 12 um)"])
    met = _met(r)
    assert len(met) and (met["d_density"] < 0).all()


# --- trade-offs -------------------------------------------------------------

def test_what_gets_worse_is_stated(db):
    """SF6HT is cheaper than N-SF6 and pays in weight and dn/dT."""
    r = find_alternatives(db, "SCHOTT-N-SF6", goals=["cheaper"])
    row = r.table[r.table["glass_id"] == "SCHOTT-SF6HT"].iloc[0]
    assert "density +1.81" in row["trade_offs"]
    assert "dn/dT" in row["trade_offs"]
    assert "cost" not in row["trade_offs"]
    assert "cost -0.8" in row["gains"]


def test_an_improvement_asked_for_costs_no_closeness(db):
    plain = find_alternatives(db, "SCHOTT-SF6").table.set_index("glass_id")
    goal = find_alternatives(db, "SCHOTT-SF6", goals=["lighter"]
                             ).table.set_index("glass_id")
    g = "SCHOTT-N-SF6"
    assert goal.loc[g, "score"] > plain.loc[g, "score"]
    assert "density" not in goal.loc[g, "differs"]


def test_best_trade_offs_come_first_and_are_not_beaten(db):
    met = _met(find_alternatives(db, "SCHOTT-N-SF6", goals=["lighter"]))
    flags = met["best_trade_off"].tolist()
    assert flags[0] and flags == sorted(flags, reverse=True)
    best = met[met["best_trade_off"]]
    for _, b in best.iterrows():
        beats = ((met["gain_lighter"] >= b["gain_lighter"])
                 & (met["score"] >= b["score"])
                 & ((met["gain_lighter"] > b["gain_lighter"])
                    | (met["score"] > b["score"])))
        assert not beats.any()


def test_a_difference_too_small_to_print_is_no_trade_off(db):
    """Two UV edges both shown as -9 nm are equal: only the closer is best."""
    met = _met(find_alternatives(db, "SCHOTT-N-SF6", goals={"uv": 8.0}))
    best = met[met["best_trade_off"]]
    for _, b in best.iterrows():
        same = met[met["gains"] == b["gains"]]
        assert b["score"] == same["score"].max()


def test_nothing_meeting_a_goal_says_how_to_look_wider(db):
    r = find_alternatives(db, "SCHOTT-N-SF6", goals={"lighter": 1.5})
    assert r.table.empty and "wider" in r.reason


def test_without_goals_nothing_changes(db):
    t = find_alternatives(db, "SCHOTT-N-SF6").table
    assert not {"goals", "gains", "trade_offs", "best_trade_off"} & set(t.columns)


# --- command line and app ---------------------------------------------------

def test_cli_but(capsys):
    assert cli(["alternatives", "N-SF6", "--maker", "SCHOTT", "--but",
                "cheaper", "uv=5"]) == 0
    out = capsys.readouterr().out
    assert "SCHOTT-SF6HT" in out and "trade-offs" in out
    assert "own reference glass" in out        # what a relative cost means
    with pytest.raises(SystemExit, match="lighter"):
        cli(["alternatives", "SCHOTT-N-SF6", "--but", "prettier"])


def test_app_search_by_goal():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    path = Path(__file__).resolve().parents[1] / "app.py"
    os.chdir(path.parent)
    app = AppTest.from_file(str(path), default_timeout=600).run()
    app.selectbox(key="alt_glass").set_value("SCHOTT-N-SF6")
    app.multiselect(key="alt_goals").set_value(["lighter"]).run()
    assert not app.exception, [str(e.value) for e in app.exception]
    t = next(d.value for d in app.dataframe if "trade_offs" in d.value.columns)
    assert len(t) and "N-SF6HT" not in set(t["glass"])


def test_what_misses_the_goal_is_counted_in_materials_not_entries(db):
    """Two pages of one crystal are one material, and one that is listed by
    another page does not miss the goal."""
    from glassmatch.band import material_keys
    keys = material_keys(db)
    goals = {"low-cte": 0.3}
    for gid in ("HOYA-FDS30", "SUMITA-K-CAFK95"):
        for goal in (goals, {"lighter": 0.05}, {"cheaper": 0.2}, {"low-tg": 10.0}):
            plain = find_alternatives(db, gid).table
            r = find_alternatives(db, gid, goals=goal)
            inside = {keys[g] for g in plain["glass_id"][plain["within_limits"]]}
            listed = {keys[g] for g in r.table["glass_id"][r.table["within_limits"]]}
            if "goal" in r.hidden:
                assert r.hidden["goal"] == len(inside - listed), (gid, goal)
