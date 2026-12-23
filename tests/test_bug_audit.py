"""Regression tests for the December 2026 bug audit: a test per defect, seen to
fail on the code before its fix, with a few control cases beside them."""
import json
import math
import os
import time

import numpy as np
import pandas as pd
import pytest

from glassmatch import cache, lens, melt
from glassmatch.cli import main as cli
from glassmatch.database import load_default_database
from glassmatch.equivalency import (EquivalencyCriteria, candidate_pairs,
                                    candidates_for)
from glassmatch.importers.agf import (decode_agf, guess_family, parse_agf_text,
                                      read_agf_file)
from glassmatch.importers.generic_csv import normalize_frame
from glassmatch.matching import DEFAULT_WEIGHTS, match_glasses
from glassmatch.validation import (validate_glass_frame,
                                   validate_transmission_frame)

NM = "NM {} 2 517642.251 1.51680 64.17 0 1 0\n"


@pytest.fixture(scope="module")
def db():
    return load_default_database()


@pytest.fixture(scope="module")
def summary(db):
    return db.summary_frame()


# --- substitution candidates --------------------------------------------------

def test_every_pair_is_canonical_and_its_deltas_are_b_minus_a(summary):
    """Pairs already in canonical order had their sides swapped but not their
    delta signs: 924 of 1,638 shipped pairs read the wrong way round."""
    p = candidate_pairs(summary)
    assert len(p) > 1000
    assert (p["glass_id_a"] < p["glass_id_b"]).all()
    assert (p["nd_b"] - p["nd_a"] - p["d_nd"]).abs().max() < 1e-5
    assert (p["vd_b"] - p["vd_a"] - p["d_vd"]).abs().max() < 1e-3


def test_candidates_for_deltas_are_candidate_minus_glass(summary):
    nd = summary.set_index("glass_id")["nd"]
    c = candidates_for(summary, "SCHOTT-N-BK7")
    assert len(c)
    for r in c.itertuples():
        assert r.d_nd == pytest.approx(nd[r.glass_id] - nd["SCHOTT-N-BK7"], abs=1e-5)


def test_candidates_for_equals_the_all_pairs_table(summary):
    """The one-glass shortcut must give what filtering every pair gives."""
    pairs = candidate_pairs(summary)
    for gid in ("SCHOTT-N-BK7", "OHARA-S-LAH66", "CDGM-H-ZF52", "HOYA-FCD1"):
        hit = pairs[(pairs["glass_id_a"] == gid) | (pairs["glass_id_b"] == gid)]
        want = {b if a == gid else a: c for a, b, c in
                zip(hit["glass_id_a"], hit["glass_id_b"], hit["confidence"])}
        got = candidates_for(summary, gid, max_results=1000)
        assert dict(zip(got.get("glass_id", []), got.get("confidence", []))) == want


def test_criteria_limits_are_used(summary):
    tight = EquivalencyCriteria(max_dnd=0.001, max_dvd=0.2)
    p = candidate_pairs(summary, tight)
    assert 0 < len(p) < len(candidate_pairs(summary))
    assert p["d_nd"].abs().max() <= 0.001 and p["d_vd"].abs().max() <= 0.2
    assert EquivalencyCriteria(
        tolerance_overrides={"nd": 0.002}).as_dict()["max_dnd"] == 0.002


def test_gate_is_a_box_not_a_circle():
    """n_d and V_d inside their own limits passes, even in the corner."""
    s = pd.DataFrame([
        {"glass_id": g, "manufacturer_id": m, "material_class": "oxide_glass",
         "status": "standard", "nd": nd, "vd": vd, "density": 2.5, "cte": 7.0,
         "tg": 550.0} for g, m, nd, vd in
        (("A", "X", 1.5000, 60.0), ("B", "Y", 1.5080, 62.4))])
    assert len(candidate_pairs(s, EquivalencyCriteria(min_confidence=0.3))) == 1


# --- command line --------------------------------------------------------------

def test_where_filters_columns_that_are_already_shown(tmp_path):
    out = tmp_path / "r.csv"
    assert cli(["search", "--where", "nd=1.70:1.71", "--top", "500",
                "--csv", str(out)]) == 0
    r = pd.read_csv(out)
    assert len(r) and r["nd"].dropna().between(1.70, 1.71).all()


@pytest.mark.parametrize("argv", [
    ["search", "--nd", "abc"], ["search", "--nd", "1.5"],
    ["search", "--where", "nd"], ["search", "--band", "x:y"]])
def test_malformed_ranges_are_explained(argv):
    with pytest.raises(SystemExit, match="LO:HI"):
        cli(argv)


def test_search_with_no_match_is_empty_not_a_crash(capsys):
    assert cli(["search", "--maker", "NOSUCHMAKER"]) == 0
    assert "no material" in capsys.readouterr().out.lower()


def test_replace_use_without_output_says_so():
    with pytest.raises(SystemExit, match="-o"):
        cli(["replace", "docs/examples/doublet.json", "SCHOTT-N-BK7",
             "--use", "OHARA-S-BSL7"])


def test_match_glasses_keeps_its_columns_when_empty(summary):
    full = match_glasses(summary.head(3), {}, DEFAULT_WEIGHTS)
    empty = match_glasses(summary.iloc[0:0], {}, DEFAULT_WEIGHTS)
    assert empty.empty and list(empty.columns) == list(full.columns)


# --- imports -------------------------------------------------------------------

def test_blank_csv_cells_are_blank_not_nan():
    raw = pd.DataFrame({"name": ["A", None, " "], "manufacturer": [None, "X", "X"],
                        "nd": [1.5, 1.6, 1.7], "vd": ["n/a", 60, 60],
                        "source": ["my lab", None, None]})
    g, p = normalize_frame(raw, "USER", "S")
    assert g["glass_id"].tolist() == ["USER-A"]
    assert g["manufacturer_id"].tolist() == ["USER"]
    assert p["notes"].tolist() == ["my lab"]
    issues = [i["issue"] for i in g.attrs["issues"]]
    assert sum("name" in i for i in issues) == 2          # both blank rows
    assert any("vd" in i for i in issues)                 # 'n/a' is reported


def test_utf16_catalog_bytes_decode_like_the_file(tmp_path):
    data = NM.format("N-BK7").encode("utf-16")
    assert len(parse_agf_text(decode_agf(data), "OHARA", "T")[0]) == 1
    f = tmp_path / "a.agf"
    f.write_bytes(data)
    assert read_agf_file(f) == decode_agf(data)


def test_three_transmission_pairs_are_not_two_triples():
    def it(line):
        t = parse_agf_text(NM.format("X") + line, "M", "S")[3]
        return t[["wavelength_um", "transmission", "thickness_mm"]].values.tolist()
    assert it("IT 0.40 0.998 0.50 0.999 0.70 0.997\n") == [
        [0.40, 0.998, 10.0], [0.50, 0.999, 10.0], [0.70, 0.997, 10.0]]
    assert it("IT 0.70 0.999 25.0 0.80 0.990 25.0\n") == [
        [0.70, 0.999, 25.0], [0.80, 0.990, 25.0]]


def test_repeated_names_never_share_a_glass_id():
    g = parse_agf_text(NM.format("X") * 4, "M", "S")[0]
    assert g["glass_id"].is_unique and g["glass_id"].iloc[:2].tolist() == [
        "M-X", "M-X-MOLD0"]


@pytest.mark.parametrize("name, family", [
    ("N-LASF9", "Lanthanum flint"), ("N-BASF2", "Barium flint"),
    ("N-KZFS4", "Anomalous dispersion"), ("N-SF11", "Dense flint"),
    ("N-FK51A", "Fluor crown"), ("N-BK7", "Borosilicate crown")])
def test_family_is_the_most_specific_match(name, family):
    assert guess_family(name) == family


def test_shipped_family_labels_match_the_rule(db):
    g = db.glasses[db.glasses["glass_name"].str.contains("LASF|KZFS|BASF")]
    assert len(g) > 50 and not (g["glass_family"] == "Dense flint").any()


# --- validation ----------------------------------------------------------------

def test_missing_manufacturer_is_flagged():
    g = pd.DataFrame({"glass_id": ["a", "b", "c"],
                      "manufacturer_id": [np.nan, " ", "X"]})
    assert [i["glass_id"] for i in validate_glass_frame(g)] == ["a", "b"]


def test_same_wavelength_at_two_thicknesses_is_not_a_duplicate():
    t = pd.DataFrame({"glass_id": "a", "wavelength_um": 0.5, "source_id": "s",
                      "transmission": [0.99, 0.98], "thickness_mm": [10.0, 25.0]})
    assert validate_transmission_frame(t) == []
    t["thickness_mm"] = 10.0
    assert len(validate_transmission_frame(t)) == 2


# --- n and k published as separate tables ----------------------------------------

def test_k_from_a_separate_table_is_used(db):
    """RII-SI-GREEN-1995 lists n and k on separate rows at shared wavelengths;
    the uncoated basis called that 'no measured k' even where both exist."""
    from glassmatch.transmission import band_transmission
    gid = "RII-SI-GREEN-1995"
    grp = db.spectral_nk[db.spectral_nk["glass_id"] == gid]
    v, basis = band_transmission(db, gid, 0.8, 1.0, "Average", t_groups={},
                                 nk_groups={gid: grp}, thickness_mm=1.0,
                                 basis="external")
    assert "no measured k" not in basis


# --- melt certificates -----------------------------------------------------------

LOT = ("{0},{1},d,1.51690\n{0},{1},F,1.52248\n{0},{1},C,1.51442\n")


def _load(db, text, fmt="csv"):
    work = melt.working_copy(db)
    return (*melt.load_lots(work, melt.read_certificates(text=text, fmt=fmt)), work)


def test_two_lots_never_become_one_glass(db):
    text = "glass,lot,line,n\n" + LOT.format("N-BK7", "12-3") + LOT.format("N-BK7", "123")
    mapping, _, problems, work = _load(db, text)
    assert work.glasses["glass_id"].is_unique
    assert len(mapping) == 1 and any("already" in why for *_, why in problems)


def test_json_certificate_keeps_the_printed_digits():
    c, = melt.read_certificates(
        text='{"glass": "N-BK7", "lot": 1, "indices": {"d": 1.51680}}', fmt="json")
    assert list(c.indices.values()) == ["1.51680"] and c.lot == "1"
    with pytest.raises(melt.MeltError, match="twice"):
        melt.read_certificates(text=json.dumps(
            [{"glass": "A", "lot": "1", "indices": {"d": 1.5}}] * 2), fmt="json")


def test_lot_measured_without_the_d_line(db, tmp_path, capsys):
    text = "glass,lot,line,n,maker\nN-BK7,Z1,g,1.52678,SCHOTT\nN-BK7,Z1,F,1.52248,SCHOTT\n"
    mapping, _, problems, work = _load(db, text)
    assert not problems
    gid = mapping["SCHOTT-N-BK7"]
    assert not ((work.properties["glass_id"] == gid)
                & (work.properties["property"] == "refractive_index_nd")).any()
    f = tmp_path / "c.csv"
    f.write_text(text, encoding="utf-8")
    assert cli(["melt", str(f)]) == 0
    assert "n_d not given" in capsys.readouterr().out


# --- lens files --------------------------------------------------------------------

ZMX = "\r\n".join([
    "VERS 1", "MODE SEQ", "UNIT MM X W X CM MR CPMM", "GCAT SCHOTT", "SURF 0",
    "  TYPE STANDARD", "  CURV 0.0", "  DISZ INFINITY", "SURF 1", "  STOP",
    "  TYPE STANDARD", "  CURV 0.02", "  DISZ 5", "  GLAS N-BK7 0 0 1.5168 64.17",
    "SURF 2", "  TYPE STANDARD", "  CURV -0.02", "  DISZ 90", "SURF 3",
    "  TYPE STANDARD", "  CURV 0.0", "  DISZ 0"]) + "\r\n"


@pytest.mark.parametrize("enc", ["utf-8", "utf-16"])
def test_rewritten_zmx_keeps_line_endings_and_encoding(db, enc):
    rx = lens.read_prescription(db, "a.zmx", data=ZMX.encode(enc))
    new, _ = lens.replace_glass(db, rx, "SCHOTT-N-BK7", "OHARA-S-BSL7")
    text, ext, got = lens.export_prescription(db, new)
    assert ext == "zmx" and got == enc
    assert text.count("\r\n") == text.count("\n") == ZMX.count("\r\n")
    same = [a == b for a, b in zip(text.split("\r\n"), ZMX.split("\r\n"))]
    assert same.count(False) == 4                 # GCAT, GLAS and two CURV lines


def test_seq_stop_by_surface_number(db):
    rx = lens.read_seq(db, "RDM\nSO 0 1E10\nS 50 5 N-BK7_SCHOTT\nS -50 90\n"
                           "STO S2\nSI 0 0\n")
    assert rx.stop == 1


def test_window_needs_no_resolving(db):
    rx = lens.from_dict(db, {"surfaces": [
        {"radius": None, "thickness": 5, "glass": "SCHOTT-N-BK7"},
        {"radius": None, "thickness": 0}]})
    new, note = lens.replace_glass(db, rx, "SCHOTT-N-BK7", "OHARA-S-BSL7")
    assert new is not None and "could not" not in note
    with pytest.raises(lens.PrescriptionError, match="afocal"):
        lens.replacement_candidates(db, rx, "SCHOTT-N-BK7")


# --- cache ---------------------------------------------------------------------------

def test_unused_cache_directories_are_removed(tmp_path, monkeypatch):
    monkeypatch.setenv("GLASSMATCH_CACHE_DIR", str(tmp_path / "c"))
    data = tmp_path / "data"
    data.mkdir()
    (data / "glasses.csv").write_text("glass_id\nA\n", encoding="utf-8")
    old, recent, other = (tmp_path / "c" / n for n in ("0" * 16, "1" * 16, "keep-me"))
    for d in (old, recent, other):
        d.mkdir(parents=True)
        (d / "x.parquet").write_bytes(b"x")
    long_ago = time.time() - 60 * 86400
    for d in (old, other):
        os.utime(d, (long_ago, long_ago))
    now = cache.directory(data)
    assert now.exists() and recent.exists() and other.exists()
    assert not old.exists()


def test_cache_files_are_written_whole(tmp_path, monkeypatch):
    """Another process must never find a half-written file under the final
    name, nor a failed write leave anything behind."""
    def broken(self, path, **k):
        assert os.path.basename(path) != "x.parquet"
        with open(path, "wb") as f:
            f.write(b"PAR1 half")
        raise OSError("disk full")
    monkeypatch.setattr(pd.DataFrame, "to_parquet", broken)
    cache.frame(tmp_path, "x", lambda: pd.DataFrame({"a": [1]}))
    assert list(tmp_path.iterdir()) == []


# --- app ------------------------------------------------------------------------------

def test_app_survives_an_empty_result_list_and_plots_ir_bands(monkeypatch, tmp_path):
    """Clearing Availability crashed every tab, a design without glass the
    lens tab; an LWIR band drew dispersion from 8 um down to 2.5 um."""
    at_mod = pytest.importorskip("streamlit.testing.v1")
    from glassmatch import plotting
    import glassmatch_app.pages.spectral as spectral
    import glassmatch_app.pages.lens_replace as lens_replace
    no_glass = tmp_path / "air.json"
    no_glass.write_text('{"surfaces": [{"radius": 50, "thickness": 5}, '
                          '{"radius": -50, "thickness": 0}]}', encoding="utf-8")
    monkeypatch.setattr(lens_replace, "EXAMPLE", no_glass)
    seen = {}

    def spy(curves, unit="nm"):
        seen.update(curves)
        return plotting.dispersion_figure(curves, unit)
    monkeypatch.setattr(spectral, "dispersion_figure", spy)
    at = at_mod.AppTest.from_file("../app.py", default_timeout=300).run()

    def pick(widgets, label):
        return next(w for w in widgets if w.label.startswith(label))
    pick(at.multiselect, "Availability").set_value([]).run()
    assert not at.exception, at.exception[0].value
    pick(at.multiselect, "Availability").set_value(["preferred", "standard"])
    pick(at.checkbox, "Include unverified mirrors").set_value(True)
    seen.clear()
    pick(at.selectbox, "Wavelength preset").set_value("LWIR (8.00-12.00 um)").run()
    assert not at.exception, at.exception[0].value
    fits = [c for c in seen.values() if len(c) and "calculated" in str(c["data_type"].iloc[0])]
    assert all("data_type" in c for c in seen.values())
    for c in fits:
        w = c["wavelength_um"]
        assert w.is_monotonic_increasing and w.min() >= 8.0 and w.max() <= 12.0


def test_design_without_glass_is_refused_not_ranked(db):
    rx = lens.from_dict(db, {"surfaces": [{"radius": 50, "thickness": 5},
                                          {"radius": -50, "thickness": 0}]})
    assert rx.glasses() == []
    with pytest.raises(lens.PrescriptionError):
        lens.replacement_candidates(db, rx, None)
    assert math.isinf(lens.analyse(db, rx)["efl"])
