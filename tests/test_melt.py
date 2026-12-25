"""Melt certificates: reading them, the index-and-dispersion offset fit and
its refusals, registering a lot as a glass, a lens with the lots, exports."""
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from glassmatch import lens, melt, thermal
from glassmatch.database import GlassDatabase

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "docs" / "examples" / "melt_certificates_example.csv"
BK7 = "SCHOTT-N-BK7"


@pytest.fixture(scope="module")
def db():
    return GlassDatabase.load()


def _cert(db, base, lines, a, b, digits=8, **kw):
    """A certificate of a lot with a known offset, printed to `digits`."""
    nd = db.n_at(base, melt.D_NM)[0]
    idx = {}
    for line in lines:
        w = melt.wavelength_nm(line)
        nc = db.n_at(base, w)[0]
        idx[w] = f"{nc + a + b * (nc - nd):.{digits}f}"
    return melt.MeltCertificate(kw.pop("glass", base), kw.pop("lot", "T1"), idx, **kw)


def test_lines_and_precision_are_read_as_written():
    assert melt.wavelength_nm("d") == melt.LINES_NM["d"]
    assert melt.wavelength_nm("nF'") == melt.LINES_NM["F'"]
    assert melt.wavelength_nm("1060") == 1060.0
    assert melt.wavelength_nm("1529.6 nm") == 1529.6
    for bad in ("x", "0.5876"):          # an unknown name; um instead of nm
        with pytest.raises(melt.MeltError):
            melt.wavelength_nm(bad)
    assert melt.printed_step("1.51680") == pytest.approx(5e-6)
    assert melt.printed_step("1.5168") == pytest.approx(5e-5)
    assert melt.printed_step("64.17") == pytest.approx(5e-3)


def test_csv_and_json_certificates():
    certs = melt.read_certificates(EXAMPLE)
    by = {c.lot: c for c in certs}
    assert set(by) == {"EXAMPLE-1", "EXAMPLE-2"}
    assert len(by["EXAMPLE-1"].indices) == 6 and by["EXAMPLE-1"].accuracy == 1e-5
    assert by["EXAMPLE-2"].vd is not None and by["EXAMPLE-2"].accuracy is None
    assert by["EXAMPLE-1"].temperature_c == 20.0
    doc = {"melts": [{"glass": "N-BK7", "maker": "SCHOTT", "lot": "J1",
                      "indices": {"d": "1.51690", "F": "1.52248"},
                      "accuracy": 2e-5}]}
    (c,) = melt.read_certificates(text=json.dumps(doc), fmt="json")
    assert c.indices[melt.D_NM] == "1.51690" and c.accuracy == 2e-5


@pytest.mark.parametrize("text,msg", [
    ("glass,lot,n\nN-BK7,1,1.5", "needs columns"),
    ("glass,lot,line,n,accuracy\nN-BK7,1,d,1.51680,1e-5\nN-BK7,1,F,1.52238,2e-5",
     "two different accuracy"),
    ("glass,lot,line,n\nN-BK7,1,d,1.51680\nN-BK7,1,d,1.51690", "given twice"),
    ("glass,lot,line,n\nN-BK7,1,q,1.51680", "unknown spectral line"),
])
def test_a_malformed_certificate_is_refused(text, msg):
    with pytest.raises(melt.MeltError, match=msg):
        melt.read_certificates(text=text, fmt="csv")


def test_the_fit_recovers_a_known_offset(db):
    cert = _cert(db, BK7, ("g", "F", "e", "d", "C", "t"), 2.3e-4, -3e-3,
                 accuracy=1e-7)
    fit = melt.fit_melt(db, cert)
    assert fit.kind == "lines"
    assert fit.a == pytest.approx(2.3e-4, abs=5e-9)      # 8 printed decimals
    assert fit.b == pytest.approx(-3e-3, abs=1e-6)
    assert fit.span_nm == (melt.LINES_NM["g"], melt.LINES_NM["t"])
    assert max(abs(r) for r in fit.residuals.values()) < 1e-8
    assert fit.n(400.0) is None and fit.n(1100.0) is None     # never extrapolated


def test_a_lot_the_model_cannot_describe_is_refused(db):
    cert = _cert(db, BK7, ("g", "F", "e", "d", "C", "t"), 2e-4, 0.0, digits=5,
                 accuracy=1e-5)
    e = melt.LINES_NM["e"]
    cert.indices[e] = f"{float(cert.indices[e]) + 1e-4:.5f}"
    with pytest.raises(melt.MeltError, match="misses the measurement at 546.074"):
        melt.fit_melt(db, cert)


def test_accuracy_is_never_finer_than_the_printed_digits(db):
    cert = _cert(db, BK7, ("F", "d", "C"), 1e-4, 0.0, digits=5, accuracy=1e-8)
    fit = melt.fit_melt(db, cert)
    assert fit.accuracy == pytest.approx(5e-6)


def test_nd_and_vd_reproduce_exactly_between_f_and_c(db):
    nd0 = db.property_value(BK7, "refractive_index_nd")
    cert = melt.MeltCertificate("N-BK7", "V1", {melt.D_NM: f"{nd0 + 3e-4:.5f}"},
                                vd="64.05", maker="SCHOTT")
    fit = melt.fit_melt(db, cert)
    assert fit.kind == "nd_vd" and fit.span_nm == (melt.F_NM, melt.C_NM)
    assert fit.n(melt.D_NM) == pytest.approx(nd0 + 3e-4, abs=1e-12)
    vd = (fit.n(melt.D_NM) - 1) / (fit.n(melt.F_NM) - fit.n(melt.C_NM))
    assert vd == pytest.approx(64.05, abs=1e-9)
    assert fit.n(melt.LINES_NM["g"]) is None


def test_one_line_is_an_offset_not_a_glass(db):
    cert = _cert(db, BK7, ("d",), 1e-4, 0.0, digits=5)
    fit = melt.fit_melt(db, cert)
    assert fit.kind == "offset" and not fit.usable
    with pytest.raises(melt.MeltError, match="one measured line"):
        melt.register(melt.working_copy(db), fit)


def test_measurement_temperature_is_brought_to_the_catalog_reference(db):
    """A lot identical to the catalog, measured at 30 C, fits to no offset."""
    idx = {}
    for line in ("F", "d", "C"):
        w = melt.LINES_NM[line]
        idx[w] = f"{thermal.index_at(db, BK7, w, 30.0)['n']:.9f}"
    fit = melt.fit_melt(db, melt.MeltCertificate(BK7, "T30", idx, accuracy=1e-6,
                                                 temperature_c=30.0))
    assert abs(fit.a) < 2e-7 and abs(fit.b) < 2e-4
    assert any("converted" in n for n in fit.notes)
    # Read at face value, the same numbers would be 10 K of dn/dT off.
    raw = melt.fit_melt(db, melt.MeltCertificate(BK7, "T?", idx, accuracy=1e-6))
    assert abs(raw.a) > 1e-5
    assert any("not stated" in n for n in raw.notes)


def test_registering_a_lot_leaves_the_shared_database_alone(db):
    n_before = len(db.glasses)
    work = melt.working_copy(db)
    fit = melt.fit_melt(work, _cert(db, BK7, ("g", "F", "d", "C", "t"), 2e-4,
                                    -2e-3, accuracy=1e-7))
    gid = melt.register(work, fit)
    assert gid == "MELT-SCHOTT-N-BK7-T1"
    assert len(db.glasses) == n_before and db.get_glass_row(gid) is None
    for w in (440.0, 587.5618, 800.0, 1013.0):
        assert work.n_at(gid, w)[0] == pytest.approx(fit.n(w), abs=melt.REFIT_TOL)
    assert work.n_at(gid, 1100.0) == (None, None)
    nd = work.property_provenance(gid, "refractive_index_nd")[0]
    assert nd["data_type"] == melt.DATA_TYPE and "lot T1" in nd["notes"]
    cte = work.property_provenance(gid, "cte")[0]
    assert cte["value"] == db.property_value(BK7, "cte")
    assert "inherited from catalog glass" in cte["notes"]
    assert melt.base_of(work, gid) == BK7
    # The lot answers n(T) with the catalog glass's dn/dT, on its own index.
    t = thermal.index_at(work, gid, 587.5618, 60.0)
    t0 = thermal.index_at(db, BK7, 587.5618, 60.0)
    assert t["n"] - t0["n"] == pytest.approx(fit.n(587.5618) - db.n_at(BK7, 587.5618)[0],
                                             abs=1e-6)


def test_a_lot_of_a_glass_known_by_measured_dndt_tables_only(db):
    """dn/dT is the glass type's: a lot uses its catalog glass's tables."""
    base = "CDGM-H-ZK1"
    assert thermal.td_record(db, base) is None
    work = melt.working_copy(db)
    fit = melt.fit_melt(work, _cert(db, base, ("F", "d", "C"), 1e-4, 0.0))
    gid = melt.register(work, fit)
    a = thermal.dn_dt(work, gid, 587.5618, 20, 40, absolute=False)
    b = thermal.dn_dt(db, base, 587.5618, 20, 40, absolute=False)
    assert a["dn_dt"] is not None and a["dn_dt"] == pytest.approx(b["dn_dt"], abs=0.01)


def test_a_lens_with_the_lots(db):
    work = melt.working_copy(db)
    mapping, fits, problems = melt.load_lots(work, melt.read_certificates(EXAMPLE))
    assert not problems and set(mapping) == {BK7, "SCHOTT-N-SF5"}
    rx = lens.read_prescription(work, ROOT / "docs" / "examples" / "doublet.json")
    cmp = melt.compare_lens(work, rx, mapping, t_c=40.0, mount_cte=23.6)
    assert cmp["reason"] is None
    rows = {r["quantity"]: r for r in cmp["rows"]}
    # Higher index lots: shorter focal length.
    assert rows["EFL"]["change"] < 0
    assert "thermal focus shift to 40 C" in rows
    assert any("g line left out" in n for n in cmp["notes"])
    # A certificate for a glass the design does not use is reported.
    none = melt.compare_lens(work, rx, {"SCHOTT-N-SF6": "X"})
    assert none["reason"] and none["unused"] == ["SCHOTT-N-SF6"]


def test_exports_carry_the_lot_and_only_its_span(db):
    from glassmatch.export_agf import export_agf
    from glassmatch.importers.agf import parse_agf_text
    work = melt.working_copy(db)
    mapping, _, _ = melt.load_lots(work, melt.read_certificates(EXAMPLE))
    ids = list(mapping.values())
    res = export_agf(work, ids)
    assert not res.skipped
    g, p, s, _, _ = parse_agf_text(res.to_bytes().decode("utf-8"), "RT", "RT")
    p = pd.DataFrame(p)
    lo = p[(p["property"] == "wl_min_um")]["value"].astype(float).tolist()
    assert sorted(lo) == pytest.approx(sorted([melt.LINES_NM["g"] / 1000,
                                               melt.F_NM / 1000]))
    nd = p[p["property"] == "refractive_index_nd"]["value"].astype(float).tolist()
    assert sorted(nd) == pytest.approx(sorted(
        work.property_value(i, "refractive_index_nd") for i in ids), abs=1e-9)
    seq = melt.export_codev_lots(work, ids)
    sf5 = seq.split("PRV")[-1]
    assert "PWL 486.1327 587.5618 656.2725" in sf5       # F, d, C only
    assert "PWL 435.8343 486.1327 546.074 587.5618 656.2725 1013.98" in seq


def test_cli_melt(tmp_path):
    agf = tmp_path / "lots.agf"
    out = subprocess.run([sys.executable, "-m", "glassmatch.cli", "melt",
                          str(EXAMPLE), "--lens",
                          str(ROOT / "docs" / "examples" / "doublet.zmx"),
                          "-T", "40", "--agf", str(agf)],
                         capture_output=True, text=True, cwd=ROOT)
    assert out.returncode == 0, out.stderr
    assert "registered as MELT-SCHOTT-N-BK7-EXAMPLE1" in out.stdout
    assert "EFL" in out.stdout and "thermal focus shift to 40 C" in out.stdout
    assert agf.read_text(encoding="utf-8").count("\nNM ") == 2
    bad = tmp_path / "bad.csv"
    bad.write_text("glass,lot,line,n\nN-BK7,X,d,1.51680\n", encoding="utf-8")
    out = subprocess.run([sys.executable, "-m", "glassmatch.cli", "melt", str(bad)],
                         capture_output=True, text=True, cwd=ROOT)
    assert out.returncode == 1 and "NOT USED" in out.stdout


def test_audit_reads_past_a_table_that_is_not_utf8(tmp_path, capsys):
    """Excel writes CSV in the Windows code page, or UTF-16 as Unicode text:
    one such file stopped the whole folder."""
    from glassmatch.cli import main
    (tmp_path / "a.csv").write_bytes("Teil,Stück\n1,2\n".encode("cp1252"))
    (tmp_path / "b.csv").write_bytes(
        "radius,thickness,glass\n50,5,N-BK7\n-50,5,\n".encode("utf-16"))
    (tmp_path / "c.csv").write_bytes("radius,thickness".encode("utf-16")[:-1])
    main(["audit", str(tmp_path)])
    out = capsys.readouterr().out
    assert "a.csv: skipped - not a lens" in out and "b.csv: 2 surfaces" in out
    assert "c.csv" in out


def test_audit_skips_tables_that_are_not_lenses(tmp_path):
    """A melt certificate (or audit's own CSV output) beside the designs is
    skipped, not reported as an unreadable lens."""
    import shutil
    for name in ("triplet.json", "melt_certificates_example.csv"):
        shutil.copy(ROOT / "docs" / "examples" / name, tmp_path / name)
    out = subprocess.run([sys.executable, "-m", "glassmatch.cli", "audit",
                          str(tmp_path)], capture_output=True, text=True, cwd=ROOT)
    assert out.returncode == 0, out.stdout
    assert "melt_certificates_example.csv: skipped - not a lens" in out.stdout
    assert "SCHOTT-F4 ->" in out.stdout
