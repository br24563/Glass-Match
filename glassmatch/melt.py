"""Melt data: the glass of one production lot, from its melt certificate.

A catalog gives a glass type's nominal index. The lot you buy differs from
it - by up to the delivery tolerance (typically a few 1e-4 in n_d) - and its
melt certificate states by how much. This module turns a certificate into a
glass GlassMatch can trace, compare and export, without pretending to know
more than the certificate says.

Certificate
-----------
Measured indices at named spectral lines or wavelengths (`LINES_NM`), or only
n_d and V_d; optionally the stated measurement accuracy and temperature.
Read from CSV (`glass,lot,line,n[,accuracy,temperature_c,maker]`, one row per
line; line `vd` carries V_d) or JSON. Each value keeps its printed text, so
its printed precision is known.

Model
-----
The lot's index is the catalog index with a two-parameter correction:

    n_melt(lambda) = n_cat(lambda) + a + b (n_cat(lambda) - n_cat(d))

`a` shifts the index; `b` scales the dispersion about the d line, keeping
the catalog's relative partial dispersions. It is fitted by least squares
to the measured lines (two or more), or set from n_d and V_d exactly (only
those two given), or reduced to `a` alone (one line). This is the usual
"index and dispersion offset" treatment of melt data; what it is NOT:

* **Not extrapolated.** n_melt is given only between the shortest and the
  longest wavelength the certificate measured (F ... C for an n_d / V_d
  certificate, whose V_d is defined by those lines). Outside, the lot's
  deviation is unknown, and a design program that evaluates the catalog
  formula there is guessing. A single measured line gives no usable glass.
* **Checked.** With three or more lines the fit must reproduce every
  measurement within MAX_RESIDUAL_SIGMAS x its accuracy - the stated one,
  and never finer than half a unit of the last printed digit. A lot the
  model cannot describe is refused, with the residuals.
* **Labelled.** Everything derived is "calculated (melt fit)" and names the
  lot; nothing a certificate does not state (CTE, dn/dT, transmission) is
  changed - those are the glass type's, inherited from the catalog glass and
  labelled so.

Temperature: a certificate's indices are converted from its stated
measurement temperature to the catalog's reference temperature with the
catalog glass's own dn/dT (glassmatch.thermal) when they differ by more
than TEMPERATURE_TOL; if that conversion is not available the certificate is
refused rather than mixed with catalog values at another temperature.

Registered lots (`register`) become glasses `MELT-<catalog id>-<lot>` in an
in-memory database only - the CSVs are never changed - with a dispersion
row refitted to n_melt over the measured span (Zemax formula 1, checked to
REFIT_TOL), so db.n_at, the lens tools and the .agf / CODE V exports use
them unchanged.
"""
from __future__ import annotations

import csv
import io
import json
import math
import re
from dataclasses import dataclass, field

# Spectral lines as melt certificates and catalogs name them (nm).
LINES_NM = {
    "i": 365.0146, "h": 404.6561, "g": 435.8343, "F'": 479.9914,
    "F": 486.1327, "e": 546.0740, "d": 587.5618, "D": 589.2938,
    "C'": 643.8469, "C": 656.2725, "r": 706.5188, "s": 852.11,
    "t": 1013.98,
}
D_NM, F_NM, C_NM = LINES_NM["d"], LINES_NM["F"], LINES_NM["C"]
LINE_TOL_NM = 0.5            # a measured wavelength within this of a line is it
MAX_RESIDUAL_SIGMAS = 2.0    # fit residual allowed, in units of accuracy
TEMPERATURE_TOL = 0.5        # K between certificate and catalog reference
REFIT_TOL = 1e-6             # stored fit vs the melt model, inside the span
FIT_LABEL = "Schott (Zemax formula 1, melt fit)"
DATA_TYPE = "calculated (melt fit)"
MEASURED_TYPE = "melt certificate"


class MeltError(ValueError):
    pass


@dataclass
class MeltCertificate:
    glass: str                         # as the certificate names it
    lot: str
    indices: dict                      # wavelength nm -> printed text
    vd: str | None = None              # printed text, when stated
    accuracy: float | None = None      # stated index accuracy (+/-)
    temperature_c: float | None = None
    maker: str | None = None
    source: str = ""                   # file the certificate came from


def wavelength_nm(line) -> float:
    """A line name ('d', "F'") or a wavelength in nm."""
    s = str(line).strip()
    if s in LINES_NM:
        return LINES_NM[s]
    if s.lower().startswith("n") and s[1:] in LINES_NM:      # 'nd', "nF'"
        return LINES_NM[s[1:]]
    try:
        v = float(s.lower().removesuffix("nm").strip())
    except ValueError:
        raise MeltError(f"unknown spectral line {line!r} (use a line name "
                        f"{', '.join(LINES_NM)} or a wavelength in nm)") from None
    if not 200.0 <= v <= 20000.0:
        raise MeltError(f"wavelength {v:g} nm is not plausible (nm expected)")
    return v


def printed_step(text: str) -> float:
    """Half a unit of the last printed digit of a number written as text."""
    s = str(text).strip().lower()
    mant = s.split("e")[0]
    exp = int(s.split("e")[1]) if "e" in s else 0
    dec = len(mant.split(".")[1]) if "." in mant else 0
    return 0.5 * 10.0 ** (exp - dec)


def _float_or_none(v):
    if v is None or str(v).strip() == "":
        return None
    return float(v)


def read_certificates(path=None, text: str | None = None,
                      fmt: str | None = None) -> list:
    """Melt certificates from a CSV or JSON file (or text)."""
    from pathlib import Path
    if text is None:
        text = Path(path).read_text(encoding="utf-8-sig")
    fmt = (fmt or (Path(str(path)).suffix.lstrip(".") if path else "csv")).lower()
    src = str(path or "")
    certs = {}
    if fmt == "json":
        # Numbers stay as printed: 1.51680 states a finer precision than 1.5168.
        doc = json.loads(text, parse_float=str, parse_int=str)
        items = doc.get("melts", doc) if isinstance(doc, dict) else doc
        for m in (items if isinstance(items, list) else [items]):
            idx = {}
            for k, v in (m.get("indices") or {}).items():
                idx[wavelength_nm(k)] = str(v)
            c = MeltCertificate(str(m["glass"]), str(m["lot"]), idx,
                                None if m.get("vd") is None else str(m["vd"]),
                                _float_or_none(m.get("accuracy")),
                                _float_or_none(m.get("temperature_c")),
                                m.get("maker"), src)
            if (c.glass, c.lot, c.maker) in certs:
                raise MeltError(f"{c.glass} lot {c.lot}: given twice")
            certs[(c.glass, c.lot, c.maker)] = c
    elif fmt == "csv":
        rows = list(csv.DictReader(io.StringIO(text)))
        need = {"glass", "lot", "line", "n"}
        if not rows or not need <= {k.strip() for k in rows[0]}:
            raise MeltError("melt CSV needs columns glass, lot, line, n "
                            "(and optionally accuracy, temperature_c, maker)")
        for r in rows:
            r = {k.strip(): (v or "").strip() for k, v in r.items() if k}
            key = (r["glass"], r["lot"], r.get("maker") or None)
            c = certs.setdefault(key, MeltCertificate(
                r["glass"], r["lot"], {}, maker=r.get("maker") or None,
                source=src))
            for name, attr in (("accuracy", "accuracy"),
                               ("temperature_c", "temperature_c")):
                v = _float_or_none(r.get(name))
                if v is not None:
                    old = getattr(c, attr)
                    if old is not None and old != v:
                        raise MeltError(f"{c.glass} lot {c.lot}: two different "
                                        f"{name} values ({old:g}, {v:g})")
                    setattr(c, attr, v)
            if r["line"].strip().lower() in ("vd", "v_d", "nu_d"):
                c.vd = r["n"]
                continue
            wl = wavelength_nm(r["line"])
            if wl in c.indices and c.indices[wl] != r["n"]:
                raise MeltError(f"{c.glass} lot {c.lot}: {r['line']} given twice")
            c.indices[wl] = r["n"]
    else:
        raise MeltError(f"unknown melt certificate format {fmt!r} (csv, json)")
    out = list(certs.values())
    for c in out:
        if not c.indices:
            raise MeltError(f"{c.glass} lot {c.lot}: no measured index")
        if c.accuracy is not None and c.accuracy <= 0:
            raise MeltError(f"{c.glass} lot {c.lot}: accuracy must be > 0")
    return out


@dataclass
class MeltFit:
    base_id: str
    lot: str
    kind: str                     # 'lines', 'nd_vd' or 'offset'
    a: float
    b: float
    span_nm: tuple                # (lo, hi) where n_melt is given
    n_d_cat: float
    measured: dict                # nm -> measured n (at the catalog T0)
    residuals: dict               # nm -> fit - measured
    accuracy: float               # the bound residuals are judged against
    notes: list = field(default_factory=list)
    certificate: MeltCertificate | None = None
    _n_cat: object = None

    def covers(self, wl_nm: float) -> bool:
        lo, hi = self.span_nm
        return lo - 1e-9 <= wl_nm <= hi + 1e-9

    def n(self, wl_nm: float):
        """n of the lot at wl_nm, or None outside the measured span."""
        if not self.covers(wl_nm):
            return None
        nc = self._n_cat(wl_nm)
        if nc is None:
            return None
        return nc + self.a + self.b * (nc - self.n_d_cat)

    @property
    def usable(self) -> bool:
        """A glass a lens can be traced in: a span, not one wavelength."""
        return self.span_nm[1] - self.span_nm[0] > 1.0

    def summary(self) -> dict:
        return {"glass_id": self.base_id, "lot": self.lot, "model": self.kind,
                "a": self.a, "b": self.b,
                "span_nm": f"{self.span_nm[0]:g}-{self.span_nm[1]:g}",
                "max_residual": max((abs(v) for v in self.residuals.values()),
                                    default=0.0),
                "accuracy": self.accuracy}


def _catalog_n(db, gid):
    def f(wl_nm):
        v, _ = db.n_at(gid, float(wl_nm))
        return v
    return f


def _to_reference_temperature(db, gid, cert, measured, notes):
    """Measured indices converted to the catalog reference temperature."""
    from glassmatch import thermal
    if cert.temperature_c is None:
        notes.append("measurement temperature not stated on the certificate; "
                     "indices used as given")
        return measured
    td = thermal.td_record(db, gid)
    t0 = td[6] if td else None
    if t0 is None:
        raise MeltError(f"{gid}: the catalog states no reference temperature, "
                        f"so indices measured at {cert.temperature_c:g} C "
                        "cannot be compared with it")
    if abs(cert.temperature_c - t0) <= TEMPERATURE_TOL:
        return measured
    out = {}
    for wl, n in measured.items():
        r = thermal.dn_dt(db, gid, wl, t0, cert.temperature_c, absolute=False)
        if r["dn_dt"] is None:
            raise MeltError(f"{gid}: indices measured at {cert.temperature_c:g} "
                            f"C cannot be brought to the catalog's {t0:g} C at "
                            f"{wl:g} nm: {r['reason']}")
        out[wl] = n - r["dn_dt"] * 1e-6 * (cert.temperature_c - t0)
    notes.append(f"indices measured at {cert.temperature_c:g} C converted to the "
                 f"catalog's {t0:g} C with the catalog glass's relative dn/dT")
    return out


def fit_melt(db, cert: MeltCertificate, base_id: str | None = None) -> MeltFit:
    """The lot's correction to its catalog glass. MeltError when the
    certificate cannot be used (with the reason)."""
    from glassmatch import lookup
    if base_id is None:
        try:
            base_id = lookup.resolve(db, cert.glass, cert.maker)
        except LookupError as e:
            raise MeltError(f"lot {cert.lot}: {e}") from None
    ncat = _catalog_n(db, base_id)
    notes = []
    measured, steps = {}, {}
    for wl, text in sorted(cert.indices.items()):
        try:
            measured[wl] = float(text)
        except ValueError:
            raise MeltError(f"lot {cert.lot}: {text!r} at {wl:g} nm is not a "
                            "number") from None
        steps[wl] = printed_step(text)
        if ncat(wl) is None:
            raise MeltError(f"lot {cert.lot}: {base_id} has no catalog index at "
                            f"{wl:g} nm (outside its fit's stated range), so the "
                            "measurement there cannot be compared with it")
    measured = _to_reference_temperature(db, base_id, cert, measured, notes)
    nd_cat = ncat(D_NM)
    if nd_cat is None:
        raise MeltError(f"{base_id}: no catalog index at the d line")
    acc = max([cert.accuracy or 0.0] + list(steps.values()))
    if cert.accuracy is None:
        notes.append(f"accuracy not stated; judged against the printed "
                     f"precision (+/-{acc:.1g})")
    wls = sorted(measured)
    near_d = [w for w in wls if abs(w - D_NM) <= LINE_TOL_NM]
    if len(wls) >= 2:
        kind = "lines"
        xs = [ncat(w) - nd_cat for w in wls]
        ys = [measured[w] - ncat(w) for w in wls]
        n = len(wls)
        mx, my = sum(xs) / n, sum(ys) / n
        sxx = sum((x - mx) ** 2 for x in xs)
        if sxx == 0:
            raise MeltError(f"lot {cert.lot}: the measured lines do not span "
                            "any dispersion")
        b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
        a = my - b * mx
        span = (wls[0], wls[-1])
        if n == 2:
            notes.append("two lines determine both parameters exactly; no "
                         "residual check is possible")
        if cert.vd is not None:
            notes.append(f"stated V_d {cert.vd} not used: the measured lines "
                         "define the dispersion")
    elif cert.vd is not None and near_d:
        kind = "nd_vd"
        nd_m = measured[near_d[0]]
        vd_m = float(cert.vd)
        nf, nc = ncat(F_NM), ncat(C_NM)
        if nf is None or nc is None:
            raise MeltError(f"{base_id}: no catalog index at F or C")
        s = ((nd_m - 1.0) / vd_m) / (nf - nc)
        a, b = nd_m - nd_cat, s - 1.0
        span = (F_NM, C_NM)
        notes.append("n_d and V_d only: dispersion scaled to the stated V_d; "
                     "given only between F and C, the lines V_d is defined by")
    else:
        kind = "offset"
        a, b = measured[wls[0]] - ncat(wls[0]), 0.0
        span = (wls[0], wls[0])
        notes.append("one measured line: an index offset at that wavelength "
                     "only - not a glass a lens can be traced in")
    fit = MeltFit(base_id, cert.lot, kind, a, b, span, nd_cat, measured, {},
                  acc, notes, cert, ncat)
    fit.residuals = {w: fit.n(w) - measured[w] for w in wls}
    if kind == "lines" and len(wls) >= 3:
        worst = max(fit.residuals.items(), key=lambda kv: abs(kv[1]))
        limit = MAX_RESIDUAL_SIGMAS * acc
        if abs(worst[1]) > limit:
            raise MeltError(
                f"lot {cert.lot}: the index-and-dispersion offset misses the "
                f"measurement at {worst[0]:g} nm by {worst[1]:+.2e}, more than "
                f"{MAX_RESIDUAL_SIGMAS:g} x the accuracy ({limit:.1e}); residuals "
                + ", ".join(f"{w:g} nm {r:+.1e}" for w, r in fit.residuals.items()))
    return fit


# ---------------------------------------------------------------------------
# A lot as a glass

def melt_glass_id(base_id: str, lot: str) -> str:
    return f"MELT-{base_id}-" + re.sub(r"[^A-Za-z0-9]+", "", str(lot)).upper()


def _refit(fit: MeltFit):
    """Zemax formula 1 coefficients reproducing n_melt over the span within
    REFIT_TOL, with the fewest terms -> (coeffs, max error) or (None, err)."""
    import numpy as np
    lo, hi = fit.span_nm
    wl = np.linspace(lo, hi, 81) / 1000.0
    n = np.array([fit.n(w * 1000.0) for w in wl])
    l2 = wl ** 2
    cols = [np.ones_like(l2), l2, 1 / l2, 1 / l2 ** 2, 1 / l2 ** 3, 1 / l2 ** 4]
    best = (None, math.inf)
    for terms in ([0, 2], [0, 1, 2], [0, 1, 2, 3], [0, 1, 2, 3, 4],
                  [0, 1, 2, 3, 4, 5]):
        A = np.column_stack([cols[t] for t in terms])
        scale = np.abs(A).max(axis=0)
        sol, *_ = np.linalg.lstsq(A / scale, n ** 2, rcond=None)
        c = [0.0] * 6
        for t, v in zip(terms, sol / scale):
            c[t] = float(v)
        from glassmatch.spectra import zemax_n
        check = np.linspace(lo, hi, 401)
        err = max(abs(zemax_n(1, c, w / 1000.0) - fit.n(w)) for w in check)
        if err < best[1]:
            best = (c, err)
        if err <= REFIT_TOL / 5:
            break
    return best if best[1] <= REFIT_TOL else (None, best[1])


_INHERIT_SKIP = {"refractive_index_nd", "abbe_number_vd", "glass_code", "dPgF",
                 "wl_min_um", "wl_max_um", "n_at_reference"}
_CACHES = ("_prop_idx", "_prop_cols", "_sm_rows", "_data_tiers", "_nref_idx",
           "_material_names", "_glass_codes")


def register(db, fit: MeltFit) -> str:
    """Add the lot to db (in memory) as glass MELT-<catalog id>-<lot> and
    return its id. MeltError when the fit is not a usable glass, or when its
    id is already taken (the id keeps only a lot's letters and digits)."""
    import pandas as pd
    if not fit.usable:
        raise MeltError(f"lot {fit.lot}: {fit.notes[-1]}")
    coeffs, err = _refit(fit)
    if coeffs is None:
        raise MeltError(f"lot {fit.lot}: no Zemax formula 1 fit reproduces the "
                        f"melt index within {REFIT_TOL:g} (best {err:.1e})")
    gid = melt_glass_id(fit.base_id, fit.lot)
    if (db.glasses["glass_id"] == gid).any():
        other = db.__dict__.get("_melt_fits", {}).get(gid)
        raise MeltError(f"{gid} is already registered"
                        + (f" (lot {other.lot})" if other else "")
                        + "; give this lot a name that differs in its letters "
                          "or digits")
    base = db.get_glass_row(fit.base_id)
    sid = f"MELT-CERT-{gid[5:]}"
    lot_note = f"melt lot {fit.lot} of {fit.base_id}"
    cert = fit.certificate
    db.sources = pd.concat([db.sources, pd.DataFrame([{
        "source_id": sid, "manufacturer": str(base["manufacturer_id"]),
        "source_name": f"Melt certificate, {fit.base_id} lot {fit.lot}",
        "source_url": "", "source_document": cert.source if cert else "",
        "publication_date": "", "access_date": "",
        "license": "user's melt certificate (local, not redistributed)",
        "notes": "; ".join(fit.notes)}])], ignore_index=True)
    row = base.to_dict()
    row.update({"glass_id": gid,
                "glass_name": f"{base['glass_name']}-M{re.sub(r'[^A-Za-z0-9]+', '', str(fit.lot))}",
                "description": f"{lot_note}: catalog glass with the "
                               "certificate's index and dispersion offset"})
    db.glasses = pd.concat([db.glasses, pd.DataFrame([row])], ignore_index=True)
    lo, hi = fit.span_nm[0] / 1000.0, fit.span_nm[1] / 1000.0
    db.sellmeier = pd.concat([db.sellmeier, pd.DataFrame([{
        "glass_id": gid, "formula": FIT_LABEL, "zemax_formula": 1,
        "coefficients": " ".join(repr(c) for c in coeffs),
        "wavelength_um": f"{lo!r}-{hi!r}", "source_id": sid,
        "notes": (f"{lot_note}: n_cat + {fit.a:+.3e} + {fit.b:+.4e} (n_cat - "
                  f"n_cat,d), refitted to Zemax formula 1 within {err:.1e} over "
                  "the measured span only")}])], ignore_index=True)
    props = []

    def add(prop, value, unit, dtype, note):
        props.append({"glass_id": gid, "property": prop, "value": value,
                      "unit": unit, "reference_wavelength_nm": float("nan"),
                      "data_type": dtype, "source_id": sid, "notes": note})
    near_d = [w for w in fit.measured if abs(w - D_NM) <= LINE_TOL_NM]
    nd = fit.n(D_NM)
    if nd is not None:          # None: the measured span does not reach d
        add("refractive_index_nd", nd, "",
            MEASURED_TYPE if near_d and fit.kind != "lines" else DATA_TYPE, lot_note)
    if fit.covers(F_NM) and fit.covers(C_NM):
        add("abbe_number_vd", (nd - 1.0) / (fit.n(F_NM) - fit.n(C_NM)), "",
            DATA_TYPE, lot_note)
    add("wl_min_um", lo, "um", DATA_TYPE, f"{lot_note}: shortest measured line")
    add("wl_max_um", hi, "um", DATA_TYPE, f"{lot_note}: longest measured line")
    bp = db.properties[db.properties["glass_id"] == fit.base_id]
    for r in bp.to_dict(orient="records"):
        if r["property"] in _INHERIT_SKIP:
            continue
        r = dict(r, glass_id=gid,
                 notes=f"inherited from catalog glass {fit.base_id} (a melt "
                       f"certificate does not restate it); {r.get('notes') or ''}")
        props.append(r)
    db.properties = pd.concat([db.properties, pd.DataFrame(props)],
                              ignore_index=True)
    db.__dict__.setdefault("_melt_base", {})[gid] = fit.base_id
    db.__dict__.setdefault("_melt_fits", {})[gid] = fit
    for k in _CACHES:
        db.__dict__.pop(k, None)
    # summary_frame is cached on disk for the shipped data; it does not list
    # melt glasses, so it is not read for them.
    return gid


def base_of(db, glass_id: str) -> str:
    """The catalog glass a registered melt glass belongs to (else itself)."""
    return db.__dict__.get("_melt_base", {}).get(str(glass_id), str(glass_id))


# ---------------------------------------------------------------------------
# A lens with melt glasses

COMPARED = (("efl", "EFL"), ("bfl", "BFL"), ("image_distance", "image distance"),
            ("axial_colour", "axial colour"),
            ("secondary_spectrum", "secondary spectrum"),
            ("extra_line_focus", "g - d focus"), ("petzval_sum", "Petzval sum"))


def compare_lens(db, rx, melts: dict, **analyse_kwargs) -> dict:
    """The design with its catalog glasses against the same design with the
    lots' glasses. melts: catalog glass_id -> registered melt glass_id.
    -> {'catalog', 'melt', 'rows', 'used', 'unused', 'notes', 'reason'}.
    The g line is dropped from both when a lot does not cover it."""
    from glassmatch import lens
    used = {b: m for b, m in melts.items() if b in rx.glasses()}
    out = {"used": used, "unused": sorted(set(melts) - set(used)),
           "notes": [], "reason": None, "rows": []}
    if not used:
        out["reason"] = "none of the certificates is for a glass in this design"
        return out
    mrx = rx
    for b, m in used.items():
        mrx = mrx.with_material(b, m)
    kw = dict(analyse_kwargs)
    cat = lens.analyse(db, rx, **kw)
    mel = lens.analyse(db, mrx, **kw)
    if mel["reason"] and kw.get("band") is None and kw.get("extra", "g") is not None:
        kw["extra"] = None
        out["notes"].append("g line left out: a lot's measured span does not "
                            "reach 435.8 nm")
        cat, mel = lens.analyse(db, rx, **kw), lens.analyse(db, mrx, **kw)
    out["catalog"], out["melt"] = cat, mel
    if cat["reason"] or mel["reason"]:
        out["reason"] = cat["reason"] or mel["reason"]
        return out
    for key, label in COMPARED:
        a, b = cat.get(key), mel.get(key)
        if a is None or b is None:
            continue
        out["rows"].append({"quantity": label, "catalog": a, "melt": b,
                            "change": b - a})
    if "thermal" in cat:
        ta, tb = cat["thermal"], mel["thermal"]
        if ta.get("reason") is None and tb.get("reason") is None:
            out["rows"].append({"quantity": f"thermal focus shift to "
                                f"{ta['t_c']:g} C", "catalog": ta["focus_shift"],
                                "melt": tb["focus_shift"],
                                "change": tb["focus_shift"] - ta["focus_shift"]})
        else:
            out["notes"].append("thermal: " + str(ta.get("reason") or tb.get("reason")))
    return out


# ---------------------------------------------------------------------------
# Using lots without touching the shared database

def working_copy(db):
    """A copy of db that lots can be registered into, leaving db (the app's
    shared, cached database) unchanged. Tables are replaced, never edited in
    place, by register(), so a shallow copy with fresh caches is enough."""
    import copy
    out = copy.copy(db)
    for k in _CACHES + ("_row_lookups", "_melt_base", "_melt_fits"):
        out.__dict__.pop(k, None)
    out.__dict__["_melt_base"] = dict(db.__dict__.get("_melt_base", {}))
    out.__dict__["_melt_fits"] = dict(db.__dict__.get("_melt_fits", {}))
    return out


def load_lots(db, certificates) -> tuple:
    """Fit and register every certificate -> (registered {catalog id: melt
    id}, fits [MeltFit], problems [(glass, lot, reason)]). A certificate that
    fails is reported, never half-used; two lots of one catalog glass are
    both registered, but only the first is mapped for a lens comparison."""
    mapping, fits, problems = {}, [], []
    for cert in certificates:
        try:
            fit = fit_melt(db, cert)
            fits.append(fit)
            gid = register(db, fit)
        except MeltError as e:
            problems.append((cert.glass, cert.lot, str(e)))
            continue
        if fit.base_id in mapping:
            problems.append((cert.glass, cert.lot,
                             f"a second lot of {fit.base_id}; the lens comparison "
                             f"uses {mapping[fit.base_id]}"))
        else:
            mapping[fit.base_id] = gid
    return mapping, fits, problems


def export_codev_lots(db, melt_ids) -> str:
    """CODE V private glasses for registered lots, each listed only at the
    wavelengths its certificate measured (one PRV block per lot)."""
    from glassmatch.export_codev import export_codev
    fits = db.__dict__.get("_melt_fits", {})
    parts = []
    for gid in melt_ids:
        fit = fits[gid]
        # The measured lines, and the span's ends (F and C for an n_d / V_d
        # certificate, which measured only d).
        wls = sorted({w for w in fit.measured if fit.covers(w)} | set(fit.span_nm))
        text, _, _ = export_codev(db, [gid], wavelengths_nm=wls)
        parts.append(text)
    return "\n".join(parts)
