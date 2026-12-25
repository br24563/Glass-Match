"""What to relax when Find Alternatives finds nothing (glassmatch.relax)."""
import os
import re
from pathlib import Path

import numpy as np
import pytest

from glassmatch import band, relax
from glassmatch import goals as gm_goals
from glassmatch.alternatives import OUTSIDE_FACTOR, find_alternatives
from glassmatch.cli import main as cli
from glassmatch.database import load_default_database

LWIR = band.PRESETS["LWIR (8 / 10 / 12 um)"]


@pytest.fixture(scope="module")
def db():
    return load_default_database()


@pytest.fixture(scope="module")
def keys(db):
    return band.material_keys(db)


def _inside(result):
    """Rows inside the limits that are known to meet the goals."""
    t = result.table
    if t.empty:
        return t
    t = t[t["within_limits"]]
    return t[t["goals"] == "met"] if result.goals else t


def _by_kind(result):
    kinds = [s.kind for s in result.suggestions]
    assert len(kinds) == len(set(kinds)) or result.goals
    return {s.kind: s for s in result.suggestions}


# --- the promise: searching again with the suggestion gives what it says -----

ROUND_TRIPS = [
    ("RII-GE-BURNETT", {}),
    ("RII-GE-BURNETT", {"band": LWIR}),
    ("RII-ZNSE-CONNOLLY", {"limits": {"n": 0.005}}),
    ("RII-ZNSE-CONNOLLY", {"band": LWIR, "limits": {"n": 0.001, "v": 2.0}}),
    ("SCHOTT-IRG24", {"limits": {"n": 0.0003, "v": 0.3}}),
    ("SCHOTT-IRG24", {"goals": ["lighter=0.5"]}),
    ("CDGM-HWS9", {}),
    ("SCHOTT-N-SF6", {"goals": ["lighter=1.5"]}),
    ("SCHOTT-N-SF6", {"goals": ["lighter=0.3"], "include_mirrors": True}),
    ("SCHOTT-N-SF6", {"goals": ["lighter=0.15", "low-cte=1"]}),
    ("SCHOTT-N-BK7", {"goals": ["low-cte=3", "low-tg=100"]}),
    ("SCHOTT-N-BK7", {"goals": ["uv=90"], "same_maker": False}),
    ("CDGM-H-K12", {}),
    ("HOYA-TAFD32", {}),
    ("RII-GAP-BOND", {}),
    ("RII-CAF2-DAIMON-20", {}),
    ("HOYA-FD60-W", {"goals": ["cheaper"]}),
]


@pytest.mark.parametrize("gid, call", ROUND_TRIPS)
def test_repeating_the_search_with_a_suggestion_gives_what_it_promises(
        db, keys, gid, call):
    r = find_alternatives(db, gid, **call)
    assert _inside(r).empty
    assert 1 <= len(r.suggestions) <= relax.MAX_SHOWN
    for s in r.suggestions:
        again = _inside(find_alternatives(db, gid, **{**call, **s.settings}))
        found = {keys[g] for g in again["glass_id"]}
        assert len(found) == s.n_materials > 0, s.text
        assert 1 <= len(s.closest) <= 2 and {keys[g] for g in s.closest} <= found
        assert len(s.closest) == min(2, s.n_materials)


def test_a_suggestion_changes_one_thing(db):
    r = find_alternatives(db, "SCHOTT-IRG24", limits={"n": 0.0003, "v": 0.3})
    assert all(len(s.settings) == 1 for s in r.suggestions)
    s = _by_kind(r)["v"]
    assert s.settings["limits"]["n"] == 0.0003             # the user's own stays


# --- the kinds of change ----------------------------------------------------

def test_the_index_limit_is_the_smallest_that_adds_a_material(db):
    r = find_alternatives(db, "RII-GE-BURNETT")
    s = _by_kind(r)["n"]
    new = s.settings["limits"]["n"]
    assert new > r.limits["n"]
    assert s.factor == pytest.approx(new / r.limits["n"])
    less = find_alternatives(db, "RII-GE-BURNETT", limits={"n": new * 0.89})
    assert _inside(less).empty
    assert f"{new:g}" in s.change and "index limit" in s.change


def test_the_v_limit_is_the_smallest_that_adds_a_material(db):
    r = find_alternatives(db, "RII-CAF2-DAIMON-20")
    s = _by_kind(r)["v"]
    new = s.settings["limits"]["v"]
    assert new > r.limits["v"]
    less = find_alternatives(db, "RII-CAF2-DAIMON-20", limits={"v": new * 0.89})
    assert _inside(less).empty
    assert f"{new:g}" in s.change and "V limit" in s.change


def test_both_limits_only_when_neither_alone_is_enough(db):
    r = find_alternatives(db, "RII-GAP-BOND")
    s = _by_kind(r)
    assert "n+v" in s and "n" not in s and "v" not in s
    new = s["n+v"].settings["limits"]
    assert new["n"] > r.limits["n"] and new["v"] > r.limits["v"]
    for one in ("n", "v"):       # not even without any limit on the other
        wide = {**r.limits, one: 1e6}
        assert _inside(find_alternatives(db, "RII-GAP-BOND", limits=wide)).empty
    assert "n+v" not in _by_kind(find_alternatives(db, "RII-GE-BURNETT"))


def test_a_smaller_improvement_is_the_largest_one_to_be_had(db):
    r = find_alternatives(db, "SCHOTT-N-SF6", goals=["lighter=1.5"])
    s = _by_kind(r)["goal"]
    new = s.settings["goals"]["lighter"]
    assert 0 < new < 1.5
    assert s.factor == pytest.approx(1.5 / new)
    step = 10.0 ** -gm_goals.GOALS["lighter"].decimals
    more = find_alternatives(db, "SCHOTT-N-SF6", goals={"lighter": new + step})
    assert _inside(more).empty
    assert f"{new:g}" in s.change and "density" in s.change


def test_dropping_a_goal_keeps_the_others_and_claims_nothing_for_it(db):
    r = find_alternatives(db, "SCHOTT-N-SF6", goals={"lighter": 0.15, "low-cte": 1.0})
    drops = [s for s in r.suggestions if s.kind == "drop goal"]
    # Giving up the CTE goal adds no more than asking less of it: not repeated.
    assert [s.settings for s in drops] == [{"goals": {"low-cte": 1.0}}]
    only = find_alternatives(db, "SCHOTT-N-SF6", goals=["lighter=1.5"])
    s = _by_kind(only)["drop goal"]
    assert s.settings["goals"] == {}
    assert "none" in s.adds and "density" in s.adds


def test_mirror_only_materials_are_offered_with_what_that_means(db):
    s = _by_kind(find_alternatives(db, "CDGM-H-K12"))["mirror"]
    assert s.settings == {"include_mirrors": True}
    assert "third-party copy of unknown date" in s.change
    tier = db.summary_frame().set_index("glass_id")["data_tier"]
    assert all(tier[g] == "unverified_mirror" for g in s.closest)
    again = find_alternatives(db, "CDGM-H-K12", include_mirrors=True)
    assert again.suggestions == []


def test_obsolete_materials_are_offered_with_what_that_means(db):
    s = _by_kind(find_alternatives(db, "HOYA-TAFD32"))["obsolete"]
    assert s.settings == {"include_obsolete": True}
    assert "no longer made" in s.change
    status = db.summary_frame().set_index("glass_id")["status"]
    assert all(status[g] == "obsolete" for g in s.closest)


# --- what is never claimed --------------------------------------------------

def test_no_value_for_a_goal_is_never_presented_as_meeting_it(db_without_csi_density):
    """N-SF6, 0.5 lighter: inside these limits only a material with no density."""
    db = db_without_csi_density
    r = find_alternatives(db, "SCHOTT-N-SF6", limits={"n": 0.03, "v": 8.0},
                          goals={"lighter": 0.5})
    assert set(r.table["goals"]) == {"unknown: density"}
    assert "known to meet the goals" in r.reason
    assert r.suggestions
    s = db.summary_frame().set_index("glass_id")
    for sug in r.suggestions:
        if sug.kind == "drop goal":
            continue
        need = sug.settings.get("goals", r.goals)["lighter"]
        for g in sug.closest:
            assert (s.loc["SCHOTT-N-SF6", "density"] - s.loc[g, "density"]
                    >= need - 1e-9)


def test_an_original_with_no_value_for_the_goal_can_only_drop_it(db):
    r = find_alternatives(db, "HOYA-FD60-W", goals=["cheaper"])
    assert [s.kind for s in r.suggestions] == ["drop goal"]


def test_a_search_that_finds_something_suggests_nothing(db, monkeypatch):
    def never(*_a, **_k):
        raise AssertionError("suggestions worked out though not needed")
    monkeypatch.setattr(relax, "suggest", never)
    assert find_alternatives(db, "SCHOTT-BK7").suggestions == []
    r = find_alternatives(db, "SCHOTT-N-SF6", goals=["lighter"])
    assert len(r.table) and r.suggestions == []


def test_when_no_change_helps_that_is_said(db):
    """No index in the band: no limit would change that."""
    r = find_alternatives(db, "SCHOTT-BK7", band=LWIR)
    assert r.suggestions == [] and "no index" in r.reason
    # No glass near N-SF6 is both this much lighter and this low in CTE, and
    # none is either: checked here change by change.
    goals = {"lighter": 0.2, "low-cte": 2.0}
    r = find_alternatives(db, "SCHOTT-N-SF6", goals=goals)
    assert r.suggestions == [] and relax.NOTHING_HELPS in r.reason
    for change in ({"goals": {"lighter": 0.2}}, {"goals": {"low-cte": 2.0}},
                   {"goals": {**goals, "lighter": 0.01}},
                   {"goals": {**goals, "low-cte": 0.1}},
                   {"limits": {"n": 0.03, "v": 9.0}},
                   {"include_mirrors": True}, {"include_obsolete": True}):
        call = {"goals": goals, **change}
        assert _inside(find_alternatives(db, "SCHOTT-N-SF6", **call)).empty
    # Two goals the original has no value for: dropping one leaves the other.
    r = find_alternatives(db, "INFRARED-ALN", goals=["cheaper", "low-tg"])
    assert r.suggestions == []
    assert relax.NOTHING_HELPS in r.reason


# --- order and rounding -----------------------------------------------------

def test_the_smallest_relative_change_comes_first(db):
    for gid, call in ROUND_TRIPS:
        got = [relax.rank_of(s) for s in find_alternatives(db, gid, **call).suggestions]
        assert got == sorted(got)


def test_a_limit_is_rounded_up_to_two_figures():
    assert relax.round_up(0.01234, 1e-4) == 0.013
    assert relax.round_up(0.00052, 1e-4) == 0.0006
    assert relax.round_up(0.02, 1e-4) == 0.02
    assert relax.round_up(451.8, 0.01) == 460.0
    assert relax.round_up(0.301, 0.01) == 0.31
    for x in np.random.default_rng(1).uniform(1e-4, 500, 300):
        up = relax.round_up(float(x), 1e-4)
        assert x * (1 - 1e-9) <= up <= x * 1.1 + 1e-4
        assert float(f"{up:g}") == up           # as printed, so as typed


# --- command line -----------------------------------------------------------

def test_cli_gives_the_option_to_type_and_it_works(capsys):
    assert cli(["alternatives", "RII-GE-BURNETT"]) == 0
    out = capsys.readouterr().out
    n = re.search(r"--tol-n (\S+)", out).group(1)
    assert cli(["alternatives", "RII-GE-BURNETT", "--tol-n", n]) == 0
    again = capsys.readouterr().out
    assert "inside" in again and "nothing is inside" not in again
    assert "--tol-n" not in again


def test_cli_goal_options_are_complete(capsys):
    base = ["alternatives", "SCHOTT-N-SF6", "--but"]
    cli([*base, "lighter=1.5"])
    out = capsys.readouterr().out
    assert re.search(r"--but lighter=0\.\d+\n", out)
    assert "leave out --but" in out
    # Every --but line repeats the goals that stay, so it can be typed as is.
    cli([*base, "lighter=0.15", "low-cte=1"])
    out = capsys.readouterr().out
    lines = [ln.strip() for ln in out.splitlines() if ln.strip().startswith("--but")]
    assert lines
    for ln in lines:
        goals = re.match(r"--but ((?:[a-z-]+(?:=[\d.]+)?(?: |$))+)", ln).group(1)
        assert cli([*base, *goals.split()]) == 0
        assert "to find some" not in capsys.readouterr().out


def test_cli_csv_is_unchanged(tmp_path, db):
    out = tmp_path / "ge.csv"
    assert cli(["alternatives", "RII-GE-BURNETT", "--csv", str(out)]) == 0
    from glassmatch.alternatives import COLUMNS
    assert out.read_text(encoding="utf-8").splitlines()[0] == ",".join(COLUMNS)


# --- app --------------------------------------------------------------------

@pytest.fixture(scope="module")
def app():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    path = Path(__file__).resolve().parents[1] / "app.py"
    os.chdir(path.parent)
    return AppTest.from_file(str(path), default_timeout=600).run()


def _buttons(app):
    assert not app.exception, [str(e.value) for e in app.exception]
    return {b.key: b for b in app.button if str(b.key).startswith("alt_relax_tab_")}


def test_app_applies_a_limit(app):
    app.selectbox(key="alt_glass").set_value("RII-GE-BURNETT").run()
    b = _buttons(app)
    assert "alt_relax_tab_n" in b
    b["alt_relax_tab_n"].click().run()
    assert not _buttons(app)
    assert app.number_input(key="alt_tol_n").value > 0.05
    t = next(d.value for d in app.dataframe if "closeness" in d.value.columns)
    assert "inside" in set(t["limits"])
    app.number_input(key="alt_tol_n").set_value(None).run()


def test_app_applies_a_smaller_improvement_then_drops_the_goal(app):
    app.selectbox(key="alt_glass").set_value("SCHOTT-N-SF6")
    app.multiselect(key="alt_goals").set_value(["lighter"]).run()
    app.number_input(key="alt_by_lighter").set_value(1.5).run()
    _buttons(app)["alt_relax_tab_goal_lighter"].click().run()
    assert not _buttons(app)
    assert 0 < app.number_input(key="alt_by_lighter").value < 1.5
    assert not [w for w in app.warning if "Session State" in str(w.value)]
    app.number_input(key="alt_by_lighter").set_value(1.5).run()
    _buttons(app)["alt_relax_tab_drop goal_lighter"].click().run()
    assert app.multiselect(key="alt_goals").value == []
    assert not _buttons(app)


def test_app_includes_obsolete_and_mirrored_materials(app):
    app.selectbox(key="alt_glass").set_value("HOYA-TAFD32").run()
    _buttons(app)["alt_relax_tab_obsolete"].click().run()
    assert app.checkbox(key="alt_obsolete").value is True and not _buttons(app)
    app.checkbox(key="alt_obsolete").set_value(False)
    app.selectbox(key="alt_glass").set_value("CDGM-H-K12").run()
    _buttons(app)["alt_relax_tab_mirror"].click().run()
    assert app.checkbox(key="alt_mirrors").value is True and not _buttons(app)


def test_the_reach_of_a_goal_search_is_stated(db):
    r = find_alternatives(db, "SCHOTT-N-SF6", goals=["lighter=1.5"])
    assert not {"n", "v", "n+v"} & set(_by_kind(r))
    assert f"{OUTSIDE_FACTOR:g} times wider" in r.reason
