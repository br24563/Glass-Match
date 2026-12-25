"""Alternatives for a whole list of materials (glassmatch.material_list)."""
import io
import os
from pathlib import Path

import pandas as pd
import pytest

from glassmatch import lens, lookup
from glassmatch import material_list as ml
from glassmatch.alternatives import find_alternatives
from glassmatch.cli import main as cli
from glassmatch.database import load_default_database
from glassmatch.manifest import data_version

FIXTURES = Path(__file__).parent / "fixtures"
# An obsolete glass, a current one, an IR crystal, a chalcogenide, a name
# nobody uses and a name two makers use.
MIXED = ["SCHOTT-SK16", "N-BK7", "RII-GE-BURNETT", "IRG24", "N-NOSUCH1", "BK7"]


@pytest.fixture(scope="module")
def db():
    return load_default_database()


@pytest.fixture(scope="module")
def mixed(db):
    return ml.find_for_list(db, ml.read_text("\n".join(MIXED)))


# --- reading a list ---------------------------------------------------------

def _names(entries):
    return [e.name for e in entries]


def test_one_name_per_line():
    got = ml.read_text("\ufeffN-BK7\r\n\n  SF6 \n# a comment\n517642\n")
    assert _names(got) == ["N-BK7", "SF6", "517642"]


@pytest.mark.parametrize("text", [
    "Item,Name,Material,Maker\n1,Front lens,BK7,SCHOTT\n2,Spacer,,\n3,Rear,SF6,",
    "Item;Name;Material;Maker\n1;Front lens;BK7;SCHOTT\n3;Rear;SF6;",
    "Item\tName\tGlass\tManufacturer\n1\tFront lens\tBK7\tSCHOTT\n3\tRear\tSF6\t",
    'Item,Name,"glass_id",Maker\n1,"Lens, front",BK7,SCHOTT\n3,Rear,SF6,'])
def test_a_table_is_read_by_its_headings(text):
    """The glass, not the part's name; empty cells are no material."""
    got = ml.read_text(text)
    assert [(e.name, e.maker) for e in got] == [("BK7", "SCHOTT"), ("SF6", "")]


def test_a_single_heading_is_not_a_material():
    assert _names(ml.read_text("Glass\nN-BK7")) == ["N-BK7"]


def test_a_table_without_a_heading_for_the_material_is_refused():
    with pytest.raises(ml.ListError, match="glass"):
        ml.read_text("Part,Size\nL1,25\nL2,30")
    for empty in ("", "\n \n", "Glass\n"):
        with pytest.raises(ml.ListError, match="no names"):
            ml.read_text(empty)
    with pytest.raises(ml.ListError, match=str(ml.MAX_NAMES)):
        ml.read_text("\n".join(f"G{i}" for i in range(ml.MAX_NAMES + 1)))


@pytest.mark.parametrize("name", ["doublet.zmx", "doublet.seq", "doublet.json"])
def test_a_lens_file_gives_its_glasses(db, name):
    want = lens.read_prescription(db, FIXTURES / name).glasses()
    got = ml.find_for_list(db, ml.read_file(name, (FIXTURES / name).read_bytes()))
    assert sorted(f.glass_id for f in got.found) == want and not got.problems


@pytest.mark.parametrize("name", ["list.txt", "list.csv", "lens.zmx"])
def test_a_utf16_file_that_is_cut_short_is_refused_with_a_reason(name):
    whole = "N-BK7\nN-SF6".encode("utf-16")
    with pytest.raises(ml.ListError, match=name):
        ml.read_file(name, whole[:-1])


def test_a_lens_file_with_a_mirror_or_an_unknown_glass_still_gives_the_rest(db):
    zmx = ("GCAT SCHOTT\nSURF 0\nSURF 1\nGLAS BK7 0 0\nSURF 2\nGLAS MIRROR 0 0\n"
           "SURF 3\nGLAS N-NOSUCH1 0 0\nSURF 4\nGLAS ___BLANK 1 0 1.5 60\nSURF 5\n")
    r = ml.find_for_list(db, ml.read_file("a.ZMX", zmx.encode("utf-16")))
    assert [f.glass_id for f in r.found] == ["SCHOTT-BK7"]      # GCAT decides
    assert [p.asked for p in r.problems] == ["N-NOSUCH1", "___BLANK"]
    assert "model glass" in r.problems[1].reason
    seq = "RDM\nSO 0 1E10\nS 10 2 NBK7_SCHOTT\nSTO -10 1 1.6:50\nS 0 0\nSI 0 0\n"
    r = ml.find_for_list(db, ml.read_file("a.seq", seq.encode()))
    assert [f.glass_id for f in r.found] == ["SCHOTT-N-BK7"]
    assert "model glass" in r.problems[0].reason


def test_a_seq_file_with_several_commands_on_a_line_names_only_its_glasses():
    seq = "RDM; DIM M\nS 50 5; STO\nS 20 3 NBK7_SCHOTT; CIR 10\nS1 50 5; CIR 9\n"
    assert lens.glass_names(seq, "seq") == [("NBK7_SCHOTT", [])]


def test_a_code_v_mirror_is_not_a_material(db):
    seq = b"RDM\nS 50 5 NBK7_SCHOTT\nS -50 -5 REFL\nSI 0 0\n"
    r = ml.find_for_list(db, ml.read_file("a.seq", seq))
    assert [f.glass_id for f in r.found] == ["SCHOTT-N-BK7"] and not r.problems


def test_a_file_that_is_no_list_is_refused_with_a_reason():
    with pytest.raises(ml.ListError, match="cannot be read as a list"):
        ml.read_text("x" * 200_000)


@pytest.mark.parametrize("extra", [{"makers": [["SCHOTT"]]}, {"makers": [3]}])
def test_a_json_lens_with_odd_makers_still_gives_its_glasses(db, extra):
    import json
    data = json.dumps({**extra, "surfaces": [{"glass": "N-BK7"}]}).encode()
    r = ml.find_for_list(db, ml.read_file("a.json", data))
    assert [f.glass_id for f in r.found] == ["SCHOTT-N-BK7"]


# --- names ------------------------------------------------------------------

def test_unknown_and_ambiguous_names_are_reported_and_do_not_stop_the_rest(mixed):
    assert [f.glass_id for f in mixed.found] == [
        "SCHOTT-SK16", "SCHOTT-N-BK7", "RII-GE-BURNETT", "SCHOTT-IRG24"]
    unknown, several = mixed.problems
    assert (unknown.asked, unknown.choices) == ("N-NOSUCH1", [])
    assert "no glass named" in unknown.reason
    assert several.asked == "BK7"
    assert {"SCHOTT-BK7", "SUMITA-BK7"} == set(several.choices)


def test_names_mean_what_the_lookup_says(db, mixed):
    for f in mixed.found:
        assert lookup.resolve(db, f.asked[0]) == f.glass_id


def test_the_same_material_twice_is_answered_once(db):
    r = ml.find_for_list(db, ml.read_text("N-BK7\nNBK7\nSCHOTT-N-BK7\nN-BK7\nBK7\nBK7"))
    assert len(r.found) == 1 and len(r.problems) == 1
    assert r.found[0].asked == ["N-BK7", "NBK7", "SCHOTT-N-BK7"]


def test_a_maker_settles_a_shared_name(db):
    r = ml.find_for_list(db, ml.read_text("Glass,Maker\nBK7,SCHOTT AG\nSF6,sumita"))
    assert [f.glass_id for f in r.found] == ["SCHOTT-BK7", "SUMITA-SF6"]
    # One maker for the list settles only the names that need it.
    r = ml.find_for_list(db, ml.read_text("BK7\nIRG24\nS-BSL7"), maker="SCHOTT")
    assert [f.glass_id for f in r.found] == ["SCHOTT-BK7", "SCHOTT-IRG24", "OHARA-S-BSL7"]
    # A maker not in the database is not ignored.
    r = ml.find_for_list(db, ml.read_text("Glass,Maker\nN-BK7,ACME"))
    assert not r.found and "ACME" in r.problems[0].reason
    assert r.problems[0].choices == ["SCHOTT-N-BK7"]


# --- the same answers as one at a time --------------------------------------

@pytest.mark.parametrize("settings", [
    {}, {"goals": ["lighter"], "include_mirrors": True},
    {"limits": {"n": 0.02}, "same_maker": False, "include_obsolete": True,
     "thickness_mm": 5.0},
    {"goals": ["uv=5", "clearer"], "band": None}])
def test_each_answer_is_that_of_a_single_search(db, settings):
    # Twice over in effect: later materials reuse what earlier ones needed.
    names = ["SCHOTT-SF6", "N-BK7", "RII-GE-BURNETT", "IRG24", "RII-ZNSE-CONNOLLY",
             "N-SF6", "SCHOTT-BK7", "CDGM-HWS9"]
    r = ml.find_for_list(db, ml.read_text("\n".join(names)), **settings)
    assert len(r.found) == len(names)
    for f in r.found:
        one = find_alternatives(db, f.glass_id, **settings)
        pd.testing.assert_frame_equal(f.result.table, one.table)
        assert repr(f.result.original) == repr(one.original)
        assert (f.result.triad, f.result.limits, f.result.reason, f.result.hidden,
                f.result.suggestions) == (one.triad, one.limits, one.reason,
                                          one.hidden, one.suggestions)


# --- the summary ------------------------------------------------------------

def test_the_summary_has_one_row_per_material(db, mixed):
    s = ml.summary(mixed).set_index("glass_id")
    assert list(s.index) == [f.glass_id for f in mixed.found]
    assert s.loc["SCHOTT-SK16", "status"] == "obsolete"
    by = {f.glass_id: f.result for f in mixed.found}
    for g in ("SCHOTT-SK16", "SCHOTT-N-BK7", "SCHOTT-IRG24"):
        t = by[g].table
        best = t[t["within_limits"]].iloc[0]
        assert s.loc[g, "best alternative"] == best["glass"]
        assert s.loc[g, "closeness"] == best["score"]
        assert s.loc[g, "differs in"] == best["differs"]
        assert s.loc[g, "inside limits"] == t["within_limits"].sum()
        assert s.loc[g, "if none"] == ""
    assert "um" in s.loc["SCHOTT-IRG24", "compared over"]
    assert "visible" in s.loc["SCHOTT-SK16", "compared over"]


def test_where_none_is_inside_the_summary_says_what_to_relax(mixed):
    row = ml.summary(mixed).set_index("glass_id").loc["RII-GE-BURNETT"]
    result = next(f.result for f in mixed.found if f.glass_id == "RII-GE-BURNETT")
    assert row["inside limits"] == 0
    # The nearest outside the limits is not passed off as an alternative.
    assert row["best alternative"] == "" and pd.isna(row["closeness"])
    assert row["if none"] == result.suggestions[0].text


def test_no_index_in_the_band_is_the_reason_given(db):
    r = ml.find_for_list(db, ml.read_text("SCHOTT-BK7"), band=(8000, 10000, 12000))
    row = ml.summary(r).iloc[0]
    assert "no index" in row["if none"] and row["best alternative"] == ""


def test_cross_references_name_the_glass_and_who_says_so(db):
    r = ml.find_for_list(db, ml.read_text("HIKARI-J-BAF10"))
    said = ml.summary(r).iloc[0]["makers' cross-references"]
    assert "N-BAF10" in said


def test_the_listing_gives_up_to_n_each(mixed):
    t = ml.listing(mixed, 2)
    assert t.groupby("original").size().tolist() == [2, 2, 2, 2]
    assert set(t.loc[t["original"] == "Ge (Burnett)", "limits"]) == {"outside"}


# --- the file to send -------------------------------------------------------

@pytest.fixture(scope="module")
def sent(mixed):
    data = ml.to_csv(mixed)
    assert data.startswith(b"\xef\xbb\xbf")         # or Excel misreads the units
    return pd.read_csv(io.BytesIO(data), keep_default_na=False, dtype=str)


def test_the_csv_has_a_row_per_original_and_alternative(sent, mixed):
    for f in mixed.found:
        rows = sent[sent["original id"] == f.glass_id]
        assert rows["alternative id"].tolist() == f.result.table["glass_id"].tolist()
        a = f.result.table.iloc[0]
        got = rows.iloc[0]
        assert float(got["closeness (0-100)"]) == a["score"]
        assert float(got["original index"]) == pytest.approx(f.result.original["n"], abs=1e-6)
        assert float(got["index difference"]) == pytest.approx(a["d_n"], abs=1e-6)
        assert got["index basis"] == a["n_basis"]
        assert got["transmission basis"] == a["transmission_basis"]
        assert got["inside limits"] in ("yes", "no")


def test_the_csv_names_what_was_not_answered(sent):
    row = sent[sent["asked for"] == "BK7"].iloc[0]
    assert row["alternative id"] == "" and "SUMITA-BK7" in row["note"]
    assert "no glass named" in sent[sent["asked for"] == "N-NOSUCH1"].iloc[0]["note"]


def test_the_csv_states_units_settings_and_data_version(db, sent):
    for c in ("density (g/cm³)", "CTE (1e-6/K)", "dn/dT (1e-6/K)", "T_g (°C)",
              "transmission (%, internal)"):
        assert {c, f"original {c}"} <= set(sent.columns)
    assert set(sent["data version"]) == {data_version()}
    assert "10 mm" in sent["settings"].iloc[0]
    r = ml.find_for_list(db, ml.read_text("N-SF6"), goals=["lighter=0.1"],
                         limits={"n": 0.02}, thickness_mm=5.0, include_mirrors=True)
    t = ml.everything(r)
    said = t["settings"].iloc[0]
    for part in ("5 mm", "index limit 0.02", "density", "0.1", "mirror-only"):
        assert part in said
    assert {"gains", "trade-offs"} <= set(t.columns)


def test_a_missing_value_is_blank_never_zero(sent, mixed):
    blank = 0
    for f in mixed.found:
        rows = sent[sent["original id"] == f.glass_id].reset_index(drop=True)
        for i, a in f.result.table.iterrows():
            for col, name in (("density", "density (g/cm³)"), ("cte", "CTE (1e-6/K)"),
                              ("dn_dt", "dn/dT (1e-6/K)"), ("tg", "T_g (°C)")):
                if a[col] != a[col]:
                    blank += 1
                    assert rows.loc[i, name] == ""
                    assert rows.loc[i, f"{name} difference"] == ""
    assert blank


# --- command line -----------------------------------------------------------

def test_cli_several_names(capsys, tmp_path):
    out = tmp_path / "out.csv"
    # 1: something on the list was not answered, as for one unknown name.
    assert cli(["alternatives", *MIXED, "--csv", str(out), "--top", "2"]) == 1
    text = capsys.readouterr().out
    assert "N-SK16" in text and "SUMITA-BK7" in text and "N-NOSUCH1" in text
    assert "index limit" in text                      # germanium's suggestion
    assert len(pd.read_csv(out)) > 20
    assert cli(["alternatives", "SCHOTT-SF6", "N-BK7"]) == 0


def test_cli_a_file(capsys, tmp_path):
    f = tmp_path / "parts.csv"
    f.write_text("Part,Glass\nL1,SCHOTT-SK16\nL2,N-BK7\n", encoding="utf-8")
    assert cli(["alternatives", str(f)]) == 0
    assert "N-SK16" in capsys.readouterr().out
    assert cli(["alternatives", str(FIXTURES / "doublet.zmx")]) == 0
    capsys.readouterr()
    with pytest.raises(SystemExit, match="nofile.csv"):
        cli(["alternatives", "nofile.csv"])
    f.write_text("Part,Size\nL1,2\nL2,3\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="glass"):
        cli(["alternatives", str(f)])


def test_cli_one_material_is_as_before(capsys):
    assert cli(["alternatives", "SCHOTT-BK7"]) == 0
    one = capsys.readouterr().out
    assert one.startswith("Alternatives to SCHOTT-BK7 (BK7, SCHOTT, status: obsolete)")
    assert "... " in one and "more (--top, or --csv for all)" in one
    with pytest.raises(SystemExit, match="ambiguous"):
        cli(["alternatives", "BK7"])


# --- app --------------------------------------------------------------------

def test_app_answers_a_pasted_list():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    path = Path(__file__).resolve().parents[1] / "app.py"
    os.chdir(path.parent)
    app = AppTest.from_file(str(path), default_timeout=600).run()
    app.radio(key="alt_mode").set_value("A list").run()
    assert not app.exception, [str(e.value) for e in app.exception]
    app.text_area(key="alt_list").set_value("\n".join(MIXED)).run()
    assert not app.exception, [str(e.value) for e in app.exception]
    s = next(d.value for d in app.dataframe if "best alternative" in d.value.columns)
    assert len(s) == 4
    assert any("RII-GE-BURNETT" in str(i.value) for i in app.info)
    said = " ".join(str(w.value) for w in app.warning)
    assert "N-NOSUCH1" in said and "SUMITA-BK7" in said
    app.text_area(key="alt_list").set_value("Part,Size\nL1,2\nL2,3").run()
    assert not app.exception and any("glass" in str(e.value) for e in app.error)
    # Looking at one material and back loses neither choice.
    app.radio(key="alt_mode").set_value("One material").run()
    assert app.selectbox(key="alt_glass").value == "SCHOTT-BK7"
    app.selectbox(key="alt_glass").set_value("SCHOTT-SK16").run()
    app.radio(key="alt_mode").set_value("A list").run()
    assert app.text_area(key="alt_list").value.startswith("Part,Size")
    app.radio(key="alt_mode").set_value("One material").run()
    assert app.selectbox(key="alt_glass").value == "SCHOTT-SK16"
    assert not app.exception
    assert not [w for w in app.warning if "Session State" in str(w.value)]
