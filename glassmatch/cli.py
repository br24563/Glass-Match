"""`glassmatch` command line: search, inspect and export without the web app.

    glassmatch version
    glassmatch info N-BK7
    glassmatch find 517642                   # by glass code; also "fused silica"
    glassmatch n N-BK7 486.1 587.6 656.3 1064
    glassmatch search --nd 1.50:1.55 --vd 60:70 --top 10
    glassmatch search --nd 1.6:1.8 --band 0.4:0.7 --tmin 99 --thickness 10
    glassmatch search --vd 55:75 --where athermal_gamma_air=-1:1 --sort athermal_gamma_air
    glassmatch search --nd 1.5:1.6 --columns gvd,group_index --wavelength 800
    glassmatch alternatives SCHOTT-SF6       # what to use instead, and how it differs
    glassmatch alternatives SCHOTT-N-SF6 --but lighter
    glassmatch alternatives IRG24 --band LWIR
    glassmatch alternatives parts.csv --csv answer.csv    # a whole list
    glassmatch columns                       # every sortable column
    glassmatch n2 --material CaF2            # nonlinear index measurements
    glassmatch export-agf SCHOTT-N-BK7 OHARA-S-BSL7 -o shortlist.agf
    glassmatch melt certs.csv --lens design.zmx   # your lots vs the catalog
    glassmatch check

Every number printed carries the same provenance rules as the app: catalog
values are the manufacturer's, computed ones say so, nothing is extrapolated.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd


def _range(text, option: str):
    """'1.5:1.6' -> (1.5, 1.6); '1.5:' or ':1.6' leave one side open."""
    lo, colon, hi = str(text).partition(":")
    try:
        if not colon:
            raise ValueError
        return (float(lo) if lo.strip() else None,
                float(hi) if hi.strip() else None)
    except ValueError:
        raise SystemExit(f"{option} needs LO:HI, two numbers with either one "
                         f"left out for no limit (got {text!r})") from None


def _resolve(db, name: str, maker: str | None = None) -> str:
    """A glass_id from an id, a catalog name, a glass code or a crystal's
    material (glassmatch.lookup); errors on no or several hits."""
    from glassmatch import lookup
    if (db.glasses["glass_id"] == name).any():
        return name
    try:
        return lookup.resolve(db, name, maker)
    except LookupError as e:
        raise SystemExit(str(e))


def cmd_find(args) -> int:
    from glassmatch import lookup
    db = _db()
    hits = lookup.find(db, args.query, args.maker, every_kind=True)
    if hits.empty:
        print(f"nothing matches {args.query!r}")
        return 1
    how = {"id": "glass id", "name": "catalog name",
           "name~": "catalog name, ignoring hyphens and spaces",
           "code": "glass code (n_d, V_d)",
           "material": "literature measurement of this material",
           "contains": "name contains the query"}
    kinds = list(dict.fromkeys(hits["match"]))
    print(f"{len(hits)} match(es) for {args.query!r} - "
          + "; ".join(f"{k}: {how[k]}" for k in kinds))
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(hits.head(args.top).to_string(index=False))
    if len(hits) > args.top:
        print(f"... {len(hits) - args.top} more (--top)")
    return 0


def _db():
    from glassmatch.database import load_default_database
    return load_default_database()


def cmd_version(args) -> int:
    from glassmatch import __version__
    from glassmatch.manifest import data_version, read_manifest
    from glassmatch.database import DEFAULT_DATA_DIR
    m = read_manifest(DEFAULT_DATA_DIR) or {}
    print(f"glassmatch {__version__}, data {data_version()}")
    for k, v in (m.get("summary") or {}).items():
        print(f"  {k}: {v}")
    print(f"  data directory: {DEFAULT_DATA_DIR}")
    return 0


def cmd_info(args) -> int:
    from glassmatch.database import PROPERTY_LABELS
    from glassmatch.spectra import describe_row
    db = _db()
    gid = _resolve(db, args.glass, args.maker)
    row = db.get_glass_row(gid)
    print(f"{gid}  ({row['glass_name']}, {row['manufacturer_id']}, "
          f"status: {row.get('status', 'standard')})")
    from glassmatch.supply import supply_flags
    srow = db.summary_frame().set_index("glass_id").loc[gid].to_dict()
    srow["glass_id"] = gid
    for level, text in supply_flags(srow):
        print(f"  supply ({level}): {text}")
    fit = db.sellmeier_for(gid, sellmeier_only=True)
    if fit is not None:
        lo, hi = db.dispersion_range(gid, fit)
        rng = f", valid {lo:g}-{hi:g} um" if lo is not None else ""
        print(f"  dispersion: verified {describe_row(fit)}{rng}")
    else:
        print("  dispersion: no verified fit (never evaluated)")
    for prop, label in PROPERTY_LABELS.items():
        for r in db.property_provenance(gid, prop):
            unit = r.get("unit") or ""
            unit = "" if unit != unit else unit
            print(f"  {label}: {r['value']} {unit}  [{r['data_type']}, "
                  f"{r['source_id']}]")
            if str(r["data_type"]).startswith("datasheet"):
                # A hand-transcribed value: its conditions and the second
                # datasheet that confirms it are part of the answer.
                print(f"      {r['notes']}")
    from glassmatch.material_properties import describe
    for headline, detail in describe(db, gid):
        print(f"  {headline}")
        print(f"      {detail}")
    return 0


def cmd_n(args) -> int:
    db = _db()
    gid = _resolve(db, args.glass, args.maker)
    if args.temperature is None and args.pressure is None and not args.absolute:
        for wl in args.wavelengths_nm:
            v, basis = db.n_at(gid, float(wl))
            print(f"{gid} n({wl:g} nm) = "
                  + (f"{v:.6f}  [{basis}]" if v is not None else
                     "unavailable (outside the source's stated range)"))
        return 0
    from glassmatch import thermal
    t = 20.0 if args.temperature is None else args.temperature
    p = thermal.P0 if args.pressure is None else args.pressure
    status = 0
    for wl in args.wavelengths_nm:
        r = thermal.index_at(db, gid, wl, t, p, absolute=args.absolute)
        head = f"{gid} n({wl:g} nm, {t:g} C) = "
        if r["n"] is None:
            print(head + f"unavailable: {r['reason']}")
            status = 1
            continue
        print(head + f"{r['n']:.6f}  [{r['basis']}; calculated]")
        print(f"   catalog n = {r['n_catalog']:.6f} at T0 = {r['t0_c']:g} C; "
              f"{r['method']}")
        for note in r["notes"]:
            print(f"   note: {note}")
    return status


def cmd_dndt(args) -> int:
    db = _db()
    gid = _resolve(db, args.glass, args.maker)
    from glassmatch import thermal
    status = 0
    for wl in args.wavelengths_nm:
        r = thermal.dn_dt(db, gid, wl, args.t1, args.t2,
                          absolute=not args.relative)
        head = (f"{gid} dn/dT({wl:g} nm, {args.t1:g} ... {args.t2:g} C, "
                f"{r['basis']}) = ")
        if r["dn_dt"] is None:
            print(head + f"unavailable: {r['reason']}")
            status = 1
            continue
        print(head + f"{r['dn_dt']:.3f}e-6/K  [{r['method']}]")
        for note in r["notes"]:
            print(f"   note: {note}")
    return status


def cmd_search(args) -> int:
    from glassmatch.importers.agf import AVAILABLE_STATUSES
    from glassmatch.matching import DEFAULT_WEIGHTS, match_glasses
    db = _db()
    summary = db.summary_frame()
    if args.maker:
        makers = {m.upper() for m in args.maker}
        summary = summary[summary["manufacturer_id"].str.upper().isin(makers)]
    # What cannot be listed is dropped first, so its bands are never computed.
    keep = set(AVAILABLE_STATUSES) | ({"obsolete"} if args.include_obsolete else set())
    if args.preferred:
        keep = {"preferred"}
    summary = summary[summary["status"].isin(keep)]
    if not args.include_mirrors:
        summary = summary[summary["data_tier"] != "unverified_mirror"]
    req = {}
    for key, text in (("nd", args.nd), ("vd", args.vd),
                      ("density", args.density), ("cte", args.cte)):
        if text:
            req[f"{key}_min"], req[f"{key}_max"] = _range(text, f"--{key}")
    if args.dndt_max is not None:
        req["dndt_abs_max"] = args.dndt_max
    trans = {}
    per_band = {}
    if args.band:
        from glassmatch.transmission import band_label, multi_band_transmission
        bands = [_range(b, "--band") for b in args.band]
        if any(lo is None or hi is None or lo >= hi for lo, hi in bands):
            raise SystemExit("--band needs LO:HI with LO < HI (um)")
        t_groups = {str(g): x for g, x in db.transmission.groupby("glass_id")}
        nk_groups = {str(g): x for g, x in db.spectral_nk.groupby("glass_id")}
        for gid in summary["glass_id"]:
            v, _, per = multi_band_transmission(
                db, gid, bands, args.mode, t_groups=t_groups,
                nk_groups=nk_groups, thickness_mm=args.thickness,
                basis=args.basis)
            trans[gid] = v
            if len(bands) > 1:
                for lo, hi, bv, _b in per:
                    per_band.setdefault(f"T_{band_label(lo, hi)}".replace(" ", ""),
                                        {})[gid] = bv
        if args.tmin is not None:
            req["transmission_min"] = args.tmin
            req["transmission_mode"] = args.mode
        if args.require_band_data:
            # No value in a band = removed, not "missing".
            summary = summary[[trans.get(g) is not None
                               for g in summary["glass_id"]]]
    # Crystals and IR materials have no catalog n_d. They are judged, and
    # shown, on n at a reference wavelength instead - the centre of the first
    # band unless --n-ref says otherwise - and the output says so.
    n_ref = args.n_ref
    if n_ref is None:
        n_ref = ((bands[0][0] + bands[0][1]) / 2.0 * 1000.0 if args.band
                 else 587.5618)
    nd_override = {}
    for gid, nd in zip(summary["glass_id"], summary["nd"]):
        if nd is None or nd != nd:
            v, _ = db.n_at(str(gid), n_ref)
            if v is not None:
                nd_override[str(gid)] = v
    out = match_glasses(summary, req, DEFAULT_WEIGHTS, transmissions=trans,
                        require_data=args.require_data,
                        nd_override=nd_override)
    if not args.all_temperatures:
        # One crystal measured at 15 temperatures is one material, not 15.
        from glassmatch.band import room_temperature_mask
        room = room_temperature_mask(out["glass"])
        if (~room).any():
            print(f"{int((~room).sum())} crystal measurement(s) made away from "
                  "room temperature hidden (--all-temperatures to include)",
                  file=sys.stderr)
        out = out[room]
    if not args.all_pages:
        # Several published measurements of one crystal are one material.
        from glassmatch.band import material_keys
        from glassmatch.matching import one_row_per_material
        n_rows = len(out)
        out = one_row_per_material(out, material_keys(db))
        if len(out) < n_rows:
            print(f"{n_rows - len(out)} further measurement(s) of crystals "
                  "already listed folded into their best-ranked one "
                  "(--all-pages to list each)", file=sys.stderr)
    n_shown = int(out["glass_id"].isin(nd_override).sum())
    if n_shown:
        print(f"nd is n at {n_ref:g} nm for {n_shown} material(s) with no "
              "catalog n_d (--n-ref to change)", file=sys.stderr)
    if args.band:
        out = out.assign(transmission_pct=out["glass_id"].map(trans),
                         **{c: out["glass_id"].map(v) for c, v in per_band.items()})
    cols = [c for c in ("glass_id", "status", "compatibility", "nd", "vd",
                        "density", "cte", "dn_dt", "transmission_pct",
                        *per_band)
            if c in out.columns]
    if "measurements" in out.columns and (out["measurements"] > 1).any():
        cols.append("measurements")
    extra = [c.strip() for c in (args.columns or "").split(",") if c.strip()]
    where = {}
    for w in args.where or []:
        col, _, rng = w.partition("=")
        col, _, maker = col.strip().partition("@")
        where[col] = _range(rng, f"--where {col}=") + ((maker,) if maker else ())
    wanted = list(dict.fromkeys(extra + list(where)
                                + ([args.sort] if args.sort else [])))
    wanted = [c for c in wanted if c not in out.columns]
    if wanted:
        from glassmatch import columns as gm_columns
        known = gm_columns.labels()
        bad = [c for c in wanted if c not in known]
        if bad:
            raise SystemExit("unknown column(s): " + ", ".join(bad)
                             + " (see `glassmatch columns`)")
        t_groups = None
        if any(c.startswith(("uv_edge_int", "t_")) and c.endswith(
                ("_calc", "355", "532", "1064", "1550")) for c in wanted):
            t_groups = {str(g): x for g, x in db.transmission.groupby("glass_id")}
        table = gm_columns.columns(db, summary, t_groups, args.thickness,
                                   args.wavelength)
        out = out.join(table[[c for c in wanted if c in table.columns]],
                       on="glass_id")
    if where:
        from glassmatch import columns as gm_columns
        try:
            mask = gm_columns.range_filter(
                out.set_index("glass_id"), where,
                keep_missing=not args.require_data,
                makers=out["manufacturer_id"].to_numpy())
        except ValueError as e:
            raise SystemExit(f"{e} (e.g. --where {next(iter(where))}@OHARA=LO:HI)")
        out = out[mask.to_numpy(dtype=bool)]
    if args.sort:
        out = out.sort_values(args.sort, ascending=not args.desc,
                              na_position="last", kind="stable")
    cols += [c for c in dict.fromkeys(extra + list(where)
                                      + ([args.sort] if args.sort else []))
             if c in out.columns and c not in cols]
    out = out[cols].head(args.top)
    if args.csv:
        out.to_csv(args.csv, index=False)
        print(f"wrote {len(out)} rows to {args.csv}")
    elif out.empty:
        print("no material meets these limits")
    else:
        with pd.option_context("display.width", 140, "display.max_columns", 20):
            print(out.to_string(index=False))
    return 0


def _goal_table(t):
    """`alternatives --but`: what each result gains and pays."""
    from glassmatch.alternatives import PROPERTIES
    return pd.DataFrame({
        "": t["best_trade_off"].map({True: "*", False: ""}),
        "glass_id": t["glass_id"], "status": t["status"],
        "gains": t["gains"].where(t["goals"] == "met", t["goals"]),
        "trade-offs": t["trade_offs"], "closeness": t["score"],
        "limits": t["within_limits"].map({True: "inside", False: "OUTSIDE"}),
        "of": t["n_compared"].astype(str) + f"/{len(PROPERTIES)}",
        "d_n": t["d_n"].map("{:+.5f}".format), "d_V": t["d_v"].map("{:+.2f}".format),
        "supply": t["supply"]})


def _relax_option(s) -> str:
    """What to type for one glassmatch.relax suggestion; a --but is given
    whole, with the goals that stay."""
    from glassmatch.goals import GOALS
    if s.kind in ("mirror", "obsolete"):
        return {"mirror": "--include-mirrors", "obsolete": "--include-obsolete"}[s.kind]
    if "goals" in s.settings:
        goals = " ".join(n if step == GOALS[n].step else f"{n}={step:g}"
                         for n, step in s.settings["goals"].items())
        return f"--but {goals}" if goals else "leave out --but"
    return " ".join(f"--tol-{k} {s.settings['limits'][k]:g}" for k in s.kind.split("+"))


def _is_list_file(name: str) -> bool:
    from glassmatch.material_list import FILE_TYPES
    return Path(name).suffix.lstrip(".").lower() in FILE_TYPES


def _write_csv(path: str, data: bytes) -> None:
    try:
        Path(path).write_bytes(data)
    except OSError as e:            # open in Excel, or no such folder
        raise SystemExit(f"{path} cannot be written: {e.strerror}") from None


def _alternatives_for_list(args, **settings) -> int:
    """`alternatives` for several names, or the names in files."""
    from glassmatch import goals as gm_goals
    from glassmatch import material_list as ml
    entries = []
    for name in args.glass:
        if not _is_list_file(name):
            entries.append(ml.Entry(name))
            continue
        try:
            entries += ml.read_file(name, Path(name).read_bytes())
        except OSError as e:
            raise SystemExit(f"{name} cannot be read: {e.strerror}") from None
        except ml.ListError as e:
            raise SystemExit(f"{name}: {e}") from None
    answer = ml.find_for_list(_db(), entries, args.maker, **settings)
    print(f"Alternatives to {len(answer.found)} material(s)\n  {answer.settings}")
    for p in answer.problems:
        print(f"  NOT ANSWERED  {p.asked}: {ml.explain(p)}")
    with pd.option_context("display.width", 250, "display.max_columns", 20,
                           "display.max_colwidth", 60, "display.max_rows", None):
        if answer.found:
            s = ml.summary(answer)
            print("\n" + s.drop(columns=["makers' cross-references", "if none"])
                  .fillna("-").to_string(index=False))
            for gid, why in zip(s["glass_id"], s["if none"]):
                if why:
                    print(f"  {gid}: none inside the limits. {why}")
        top = ml.listing(answer, 3 if args.top is None else args.top)
        if len(top):
            top = top.rename(columns={"Δn": "d_n", "ΔV": "d_V"}).assign(
                original=top["original"].mask(top["original"].duplicated(), ""))
            for c, fmt in (("d_n", "{:+.5f}"), ("d_V", "{:+.2f}")):
                top[c] = top[c].map(fmt.format)
            blank = [c for c in top if (top[c] == "").all()]
            print("\n" + top.drop(columns=blank).to_string(index=False))
    if args.csv:
        _write_csv(args.csv, ml.to_csv(answer))
        print(f"wrote everything to {args.csv}")
    for note in gm_goals.notes(settings["goals"]):
        print(note)
    print("Differences are alternative - original. Candidates to review, not "
          "equivalences: check the datasheet and melt data.")
    return int(bool(answer.problems) or any(f.result.table.empty for f in answer.found))


def cmd_alternatives(args) -> int:
    from glassmatch import alternatives as alt
    from glassmatch import goals as gm_goals
    try:
        goals = gm_goals.parse(args.but)
    except ValueError as e:
        raise SystemExit(f"--but: {e}") from None
    band = ("auto" if args.band.lower() == "auto"
            else _triad(args.band, "--band"))
    limits = {k: v for k, v in (("n", args.tol_n), ("v", args.tol_v))
              if v is not None}
    settings = dict(band=band, limits=limits, goals=goals,
                    include_mirrors=args.include_mirrors,
                    include_obsolete=args.include_obsolete,
                    same_maker=not args.other_makers, thickness_mm=args.thickness)
    if len(args.glass) > 1 or _is_list_file(args.glass[0]):
        return _alternatives_for_list(args, **settings)
    db = _db()
    gid = _resolve(db, args.glass[0], args.maker)
    r = alt.find_alternatives(db, gid, **settings)
    row = db.get_glass_row(gid)
    print(f"Alternatives to {gid} ({row['glass_name']}, {row['manufacturer_id']}, "
          f"status: {row.get('status', 'standard')}) - compared over {r.band_label}")
    if r.original:
        print("  original: " + ", ".join(
            f"{label} {r.original[p]:.5g}" for p, (label, _w) in alt.PROPERTIES.items()
            if r.original[p] == r.original[p]))
        print(f"  limits: index {r.limits['n']:g}, V {r.limits['v']:.3g}; "
              f"transmission is internal, at {r.thickness_mm:g} mm")
    if goals:
        print("  must improve on: " + ", ".join(
            f"{gm_goals.GOALS[n].label} by {step:g} {gm_goals.GOALS[n].unit}"
            for n, step in goals.items()))
    if r.reason:
        print(f"  {r.reason}")
    for name, text in (("goal", "that do not meet the goals"),
                       ("mirror", "known only from third-party mirrors "
                                  "(--include-mirrors)"),
                       ("obsolete", "obsolete (--include-obsolete)")):
        if r.hidden.get(name):
            print(f"  not listed, inside the limits: {r.hidden[name]} {text}")
    if r.suggestions:
        print("  to find some, change ONE of these:")
        for s in r.suggestions:
            print(f"    {_relax_option(s)}\n        {s.text}")
    if r.table.empty:
        return 1
    top = 15 if args.top is None else args.top
    t = r.table.head(top)
    if args.csv:
        _write_csv(args.csv, r.table.to_csv(index=False).encode("utf-8"))
        print(f"wrote {len(r.table)} rows to {args.csv}")
        return 0
    show = _goal_table(t) if goals else pd.DataFrame({
        "glass_id": t["glass_id"], "status": t["status"], "closeness": t["score"],
        "limits": t["within_limits"].map({True: "inside", False: "OUTSIDE"}),
        "of": t["n_compared"].astype(str) + f"/{len(alt.PROPERTIES)}",
        "d_n": t["d_n"].map("{:+.5f}".format), "d_V": t["d_v"].map("{:+.2f}".format),
        "d_P": t["d_p"].map("{:+.4f}".format),
        "d_T%": t["d_transmission"].map("{:+.1f}".format),
        "d_density": t["d_density"].map("{:+.2f}".format),
        "d_CTE": t["d_cte"].map("{:+.1f}".format),
        "d_dn/dT": t["d_dn_dt"].map("{:+.1f}".format),
        "differs in": t["differs"], "supply": t["supply"],
    }).replace("+nan", "-").replace("nan", "-")
    if (t["cross_reference"] != "").any():
        show.insert(2, "maker's cross-reference", t["cross_reference"])
    with pd.option_context("display.width", 250, "display.max_columns", 20,
                           "display.max_colwidth", 120):
        print(show.to_string(index=False))
    if len(r.table) > top:
        print(f"... {len(r.table) - top} more (--top, or --csv for all)")
    if goals:
        print("* best trade-off: nothing else listed gains as much and stays as "
              "close. trade-offs: what gets worse.")
    if "cheaper" in goals or r.table.get("trade_offs", pd.Series(dtype=str)
                                         ).str.contains("cost").any():
        print(gm_goals.COST_NOTE)
    for note in gm_goals.notes(goals):
        print(note)
    print("Differences are alternative - original. 'of': how many properties both "
          "have a value for;\nthe others are not scored. Candidates to review, not "
          "equivalences: check the datasheet and melt data.")
    return 0


def cmd_columns(args) -> int:
    from glassmatch import columns as gm_columns
    from glassmatch.database import MAKER_SCALE_COLUMNS
    rows = [{"column": c, "meaning": lab, "unit": unit,
             "note": "maker's own scale" if c in MAKER_SCALE_COLUMNS else ""}
            for c, (lab, unit) in gm_columns.labels().items()]
    with pd.option_context("display.width", 160, "display.max_colwidth", 70,
                           "display.max_rows", 500):
        print(pd.DataFrame(rows).to_string(index=False))
    return 0


def cmd_n2(args) -> int:
    db = _db()
    t = db.nonlinear_n2
    if t.empty:
        raise SystemExit("no n2 data (run scripts/merge_refractiveindex.py)")
    if args.material:
        t = t[t["material"].str.upper() == args.material.upper()]
    t = t.assign(n2_1e20=t["n2_m2_per_w"] * 1e20).sort_values(
        "n2_m2_per_w", kind="stable")
    with pd.option_context("display.width", 160):
        print(t[["material", "wavelength_um", "n2_1e20", "pulse_duration_s",
                 "method", "source_id"]].rename(
            columns={"n2_1e20": "n2 (1e-20 m2/W)"}).to_string(index=False))
    return 0


def _rx(db, path):
    from glassmatch import lens
    try:
        return lens.read_prescription(db, path)
    except (lens.PrescriptionError, OSError, ValueError, KeyError) as e:
        raise SystemExit(f"cannot read {path}: {e}")


def _mm(v):
    return "n/a" if v is None or v != v else f"{v:+.5f} mm"


def _design_band(args):
    """(short, mid, long) nm from --design-band (a preset name such as LWIR,
    or SHORT:MID:LONG in nm), or None for the visible F / d / C / g lines."""
    v = getattr(args, "design_band", None)
    return _triad(v, "--design-band") if v else None


def _triad(v: str, option: str):
    """A band preset's name or SHORT:MID:LONG as a triad in nm; None for the
    visible."""
    from glassmatch import band
    if ":" in v:
        try:
            t = tuple(float(x) for x in v.split(":"))
        except ValueError:
            raise SystemExit(f"{option} SHORT:MID:LONG takes numbers in nm") from None
        if len(t) != 3 or not (t[0] < t[1] < t[2]):
            raise SystemExit(f"{option} needs SHORT < MID < LONG (nm)")
        return t
    key = next((k for k in band.PRESETS if k.upper().startswith(v.upper())), None)
    if key is None:
        raise SystemExit(f"unknown band {v!r}: " + ", ".join(band.PRESETS))
    return None if key.startswith("Visible") else band.PRESETS[key]


def _lines_label(tri) -> tuple:
    """Labels for the primary line, axial colour and secondary spectrum."""
    if tri is None:
        return "d line", "F-C", "d-(F+C)/2"
    s, m, lo = (f"{w / 1000:g}" for w in tri)
    return f"{m} um", f"{s}-{lo} um", f"{m}-({s}+{lo})/2 um"


def cmd_lens(args) -> int:
    from glassmatch import lens
    db = _db()
    rx = _rx(db, args.file)
    tri = _design_band(args)
    a = lens.analyse(db, rx, t_c=args.temperature, mount_cte=args.mount_cte,
                     allow_cte_extrapolation=args.allow_cte_extrapolation,
                     band=tri)
    prim, ax, sec = _lines_label(tri)
    status = dict(zip(db.glasses["glass_id"], db.glasses["status"]))
    print(f"{rx.name or args.file}: {len(rx.surfaces)} surfaces, glasses "
          + ", ".join(f"{g} [{status.get(g, '')}]" for g in rx.glasses()))
    if a["reason"]:
        print(f"cannot trace: {a['reason']}"
              + ("  (an IR design? try --design-band MWIR or LWIR)"
                 if tri is None else ""))
        return 1
    print(f"  EFL {a['efl']:.5f} mm   BFL {a['bfl']:.5f} mm   "
          f"Petzval sum {a['petzval_sum']:.6f} 1/mm  ({prim})")
    print(f"  primary axial colour {ax} {_mm(a['axial_colour'])}   secondary "
          f"spectrum {sec} {_mm(a['secondary_spectrum'])}"
          + (f"   g-d {_mm(a['extra_line_focus'])}" if tri is None else ""))
    th = a.get("thermal")
    if th:
        if th["reason"]:
            print(f"  thermal: unavailable - {th['reason']}")
        else:
            print(f"  thermal 20 -> {args.temperature:g} C (mount CTE "
                  f"{args.mount_cte:g}e-6/K): focus shift "
                  f"{_mm(th['focus_shift'])}, EFL change {_mm(th['efl_change'])}")
            for n in th["notes"]:
                print(f"    note: {n}")
    print("  First-order (paraxial) screening only: no aberrations beyond "
          "first order.")
    return 0


def cmd_replace(args) -> int:
    from glassmatch import lens
    db = _db()
    rx = _rx(db, args.file)
    status = dict(zip(db.glasses["glass_id"], db.glasses["status"]))
    if args.glass:
        try:
            old = [lens.resolve_glass(db, args.glass,
                                      [args.maker] if args.maker else
                                      sorted({g.split("-")[0] for g in rx.glasses()}))]
        except lens.PrescriptionError as e:
            raise SystemExit(str(e))
        if old[0] not in rx.glasses():
            raise SystemExit(f"{old[0]} is not used in {args.file}")
    else:
        old = [g for g in rx.glasses() if status.get(g) == "obsolete"]
        if not old:
            print("no obsolete glass in this design; name one to replace")
            return 0
    from glassmatch.importers.agf import AVAILABLE_STATUSES
    mode = "efl" if args.resolve_surface else args.mode
    tri = _design_band(args)
    line = tri[1] if tri else "d"
    ax = _lines_label(tri)[1]
    if args.use:
        # Write the design with one chosen replacement, nothing else changed.
        if not args.output:
            raise SystemExit("--use needs -o FILE to write the new design to")
        if len(old) != 1:
            raise SystemExit("--use needs exactly one glass to replace "
                             "(name it)")
        try:
            new_id = lens.resolve_glass(db, args.use, [args.use_maker]
                                        if args.use_maker else ())
            base = lens.analyse(db, rx, band=tri)
            new_rx, note = lens.replace_glass(
                db, rx, old[0], new_id, mode,
                resolve_surface=(args.resolve_surface - 1
                                 if args.resolve_surface else None),
                target_efl=base.get("efl"), line=line)
            if new_rx is None:
                raise SystemExit(f"cannot replace: {note}")
            text, ext, enc = lens.export_prescription(
                db, new_rx, "json" if args.output.lower().endswith(".json")
                else None)
        except lens.PrescriptionError as e:
            raise SystemExit(str(e))
        with open(args.output, "w", encoding=enc, newline="") as f:
            f.write(text)
        a = lens.analyse(db, new_rx, band=tri)
        print(f"wrote {args.output} ({ext}): {old[0]} -> {new_id}; {note or 'curvatures kept'}")
        print(f"  EFL {base['efl']:.5f} -> {a['efl']:.5f} mm, {ax} "
              f"{_mm(base['axial_colour'])} -> {_mm(a['axial_colour'])}")
        print("First-order (paraxial) screening only: verify the new design "
              "in an optical design program.")
        return 0
    for g in old:
        try:
            base, df = lens.replacement_candidates(
                db, rx, g, tol_nd=args.tol_nd, tol_vd=args.tol_vd,
                statuses=(None if not args.all_statuses else
                          AVAILABLE_STATUSES + ("obsolete",)),
                resolve_surface=(args.resolve_surface - 1
                                 if args.resolve_surface else None),
                t_c=args.temperature, mount_cte=args.mount_cte,
                allow_cte_extrapolation=args.allow_cte_extrapolation,
                max_results=args.top, efl_tol_pct=args.efl_tol,
                include_mirrors=args.include_mirrors, mode=mode, band=tri,
                tol_v_pct=args.tol_v_pct)
        except lens.PrescriptionError as e:
            raise SystemExit(str(e))
        print(f"Replacing {g} [{status.get(g, '')}] - design EFL "
              f"{base['efl']:.4f} mm, {ax} {_mm(base['axial_colour'])}")
        if df.empty:
            print("  no candidate within the tolerances")
            continue
        if args.csv:
            df.to_csv(sys.stdout, index=False, lineterminator="\n")
        else:
            show = [c for c in ("glass_id", "status", "nd", "vd",
                                "colour_change_mm", "efl_change_pct",
                                "petzval_change", "ray_height_change_pct",
                                "thermal_shift_change_mm", "supply", "note")
                    if c in df.columns]
            with pd.option_context("display.width", 250,
                                   "display.max_columns", 20,
                                   "display.max_colwidth", 60):
                print(df[show].round(5).to_string(index=False))
    print("First-order (paraxial) screening only: verify any replacement in "
          "an optical design program.")
    return 0


def cmd_audit(args) -> int:
    """Every obsolete glass in a folder of lens files, with candidates."""
    from pathlib import Path

    from glassmatch import lens
    db = _db()
    status = dict(zip(db.glasses["glass_id"], db.glasses["status"]))
    files = sorted(f for ext in ("zmx", "seq", "json", "csv")
                   for f in Path(args.directory).rglob(f"*.{ext}"))
    if not files:
        raise SystemExit(f"no .zmx / .seq / .json / .csv files in {args.directory}")
    rows, problems = [], 0
    for f in files:
        if f.suffix.lower() == ".csv":
            # A design folder holds other tables too (melt certificates, this
            # command's own --csv output): a CSV without the prescription
            # columns is not a lens, and not a failure.
            try:
                text, _ = lens.file_text(f.read_bytes())
                head = (text.splitlines() or [""])[0].lower()
            except (OSError, UnicodeDecodeError):
                head = ""
            cols = {c.strip() for c in head.split(",")}
            if not {"radius", "thickness"} <= cols:
                print(f"{f}: skipped - not a lens prescription (no radius / "
                      "thickness columns)")
                continue
        try:
            rx = lens.read_prescription(db, f)
        except (lens.PrescriptionError, ValueError, KeyError, OSError) as e:
            print(f"{f}: not read - {e}")
            problems += 1
            continue
        obs = [g for g in rx.glasses() if status.get(g) == "obsolete"]
        print(f"{f}: {len(rx.surfaces)} surfaces, "
              + (f"obsolete: {', '.join(obs)}" if obs else "no obsolete glass"))
        for g in obs:
            try:
                _, df = lens.replacement_candidates(
                    db, rx, g, tol_nd=args.tol_nd, tol_vd=args.tol_vd,
                    max_results=args.top, mode=args.mode,
                    band=_design_band(args), tol_v_pct=args.tol_v_pct)
            except lens.PrescriptionError as e:
                print(f"   {g}: {e}")
                problems += 1
                continue
            cands = (", ".join(f"{r.glass_id} ({r.colour_change_mm:.4f} mm)"
                               for r in df.itertuples()) if not df.empty
                     else "none within the tolerances")
            print(f"   {g} -> {cands}")
            for r in df.itertuples():
                rows.append({"file": str(f), "obsolete": g,
                             "candidate": r.glass_id,
                             "colour_change_mm": r.colour_change_mm,
                             "efl_change_pct": r.efl_change_pct,
                             "ray_height_change_pct": r.ray_height_change_pct,
                             "supply": r.supply})
    if args.csv:
        pd.DataFrame(rows).to_csv(args.csv, index=False)
        print(f"wrote {len(rows)} rows to {args.csv}")
    print("Each obsolete glass is ranked on its own with the others kept; "
          "first-order (paraxial) screening only.")
    return 1 if problems else 0


def cmd_band(args) -> int:
    """n, V and P for a wavelength band, every material that can give them."""
    from glassmatch import band
    db = _db()
    if args.triad:
        triad = tuple(args.triad)
    else:
        key = next((k for k in band.PRESETS if k.upper().startswith(args.preset.upper())), None)
        if key is None:
            raise SystemExit(f"unknown preset {args.preset!r}: "
                             + ", ".join(band.PRESETS))
        triad = band.PRESETS[key]
    try:
        bt = band.band_table(db, triad)
    except ValueError as e:
        raise SystemExit(str(e))
    s = db.summary_frame().set_index("glass_id")
    bt = bt.join(s[["glass", "status", "data_tier"]], on="glass_id")
    if not args.include_mirrors:
        bt = bt[bt["data_tier"] != "unverified_mirror"]
    if not args.include_obsolete:
        bt = bt[bt["status"] != "obsolete"]
    if not args.all_temperatures:
        bt = bt[band.room_temperature_mask(bt["glass"])]
    bt = bt.sort_values("v_band", ascending=False).head(args.top)
    print(f"{band.triad_label(triad)}: V = (n_mid - 1)/(n_short - n_long), "
          "P = (n_mid - n_long)/(n_short - n_long) - calculated")
    if args.csv:
        bt.to_csv(args.csv, index=False)
        print(f"wrote {len(bt)} rows to {args.csv}")
    else:
        with pd.option_context("display.width", 200, "display.max_columns", 12):
            print(bt[["glass_id", "glass", "n_mid", "v_band", "p_band", "n_basis"]]
                  .round(5).to_string(index=False))
    return 0


def cmd_export_codev(args) -> int:
    from glassmatch.export_codev import DEFAULT_WAVELENGTHS_NM, export_codev
    db = _db()
    ids = [_resolve(db, g) for g in args.glasses]
    text, exported, skipped = export_codev(
        db, ids, args.wavelengths or DEFAULT_WAVELENGTHS_NM)
    with open(args.output, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    print(f"wrote {len(exported)} private glass(es) to {args.output}")
    for gid, why in skipped:
        print(f"  skipped {gid}: {why}")
    return 0


def cmd_export_agf(args) -> int:
    from glassmatch.export_agf import export_agf
    db = _db()
    ids = [_resolve(db, g) for g in args.glasses]
    res = export_agf(db, ids)
    with open(args.output, "w", encoding="utf-8", newline="") as f:
        f.write(res.text)
    print(f"wrote {len(res.exported)} glass(es) to {args.output}")
    for gid, why in res.skipped:
        print(f"  skipped {gid}: {why}")
    return 0


def _melt_lines(db, fit, gid) -> list:
    """Human-readable lines describing one fitted lot."""
    worst = max((abs(v) for v in fit.residuals.values()), default=0.0)
    lo, hi = fit.span_nm
    span = f"{lo:g} nm" if hi - lo <= 1.0 else f"{lo:g}-{hi:g} nm"
    out = [f"{fit.base_id} lot {fit.lot}: {fit.kind} model, "
           f"{len(fit.measured)} measured index value(s)"
           + (" and V_d" if fit.kind == "nd_vd" else "") + f", given at {span}",
           f"   dn = a + b (n_cat - n_cat,d): a = {fit.a:+.3e}, b = {fit.b:+.4e}; "
           f"worst residual {worst:.1e} (accuracy {fit.accuracy:.1e})"]
    if gid:
        nd0 = db.property_value(fit.base_id, "refractive_index_nd")
        vd0 = db.property_value(fit.base_id, "abbe_number_vd")
        nd1 = db.property_value(gid, "refractive_index_nd")
        vd1 = db.property_value(gid, "abbe_number_vd")
        txt = f"   registered as {gid}: "
        if nd0 is not None and nd1 is not None:
            txt += f"n_d {nd0:.6f} -> {nd1:.6f} ({nd1 - nd0:+.2e})"
        else:
            txt += "n_d not given (no catalog n_d, or the lot was not measured there)"
        if vd0 is not None and vd1 is not None:
            txt += f", V_d {vd0:.3f} -> {vd1:.3f} ({vd1 - vd0:+.3f})"
        out.append(txt)
    out += [f"   note: {n}" for n in fit.notes]
    return out


def cmd_melt(args) -> int:
    from glassmatch import melt
    db = _db()
    certs = []
    for f in args.certificates:
        try:
            certs += melt.read_certificates(f)
        except (melt.MeltError, OSError, ValueError, KeyError) as e:
            raise SystemExit(f"cannot read {f}: {e}")
    mapping, fits, problems = melt.load_lots(db, certs)
    registered = {(f.base_id, f.lot): g for g, f in
                  db.__dict__.get("_melt_fits", {}).items()}
    for fit in fits:
        for line in _melt_lines(db, fit, registered.get((fit.base_id, fit.lot))):
            print(line)
    for glass, lot, why in problems:
        print(f"{glass} lot {lot}: NOT USED - {why}")
    if args.lens:
        rx = _rx(db, args.lens)
        cmp = melt.compare_lens(db, rx, mapping, t_c=args.temperature,
                                mount_cte=args.mount_cte)
        print()
        print(f"{rx.name or args.lens}: catalog glasses vs the lots "
              f"({', '.join(f'{b} -> {m}' for b, m in cmp['used'].items()) or 'none'})")
        if cmp["reason"]:
            print(f"  unavailable: {cmp['reason']}")
        else:
            print(f"  {'quantity':34s} {'catalog':>14s} {'melt':>14s} {'change':>12s}")
            for r in cmp["rows"]:
                unit = "1/mm" if r["quantity"] == "Petzval sum" else "mm"
                print(f"  {r['quantity']:34s} {r['catalog']:+14.6f} "
                      f"{r['melt']:+14.6f} {r['change']:+12.2e}  {unit}")
        for n in cmp["notes"]:
            print(f"  note: {n}")
        if cmp["unused"]:
            print(f"  not in this design: {', '.join(cmp['unused'])}")
        print("  First-order (paraxial) screening only.")
    ids = list(db.__dict__.get("_melt_fits", {}))
    if args.agf and ids:
        from glassmatch.export_agf import export_agf
        res = export_agf(db, ids)
        with open(args.agf, "w", encoding="utf-8", newline="") as f:
            f.write(res.text)
        print(f"wrote {len(res.exported)} melt glass(es) to {args.agf} "
              "(LD = each lot's measured span)")
        for gid, why in res.skipped:
            print(f"  skipped {gid}: {why}")
    if args.codev and ids:
        with open(args.codev, "w", encoding="utf-8", newline="") as f:
            f.write(melt.export_codev_lots(db, ids))
        print(f"wrote {len(ids)} melt glass(es) to {args.codev} (each at its "
              "measured wavelengths only)")
    # 0: every certificate used; 2: some refused; 1: none could be used.
    return 0 if not problems else (1 if not ids else 2)


def cmd_check(args) -> int:
    from glassmatch.database import DEFAULT_DATA_DIR
    from glassmatch.manifest import data_version, stale_files
    bad = stale_files(DEFAULT_DATA_DIR)
    if bad:
        print("data differs from MANIFEST.json: " + ", ".join(bad))
        return 1
    print(f"data {data_version()} matches its manifest")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="glassmatch", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("version", help="package and data version").set_defaults(
        func=cmd_version)
    p = sub.add_parser("find", help="every material a name, glass code "
                       "(517642) or crystal (\"fused silica\") can mean")
    p.add_argument("query")
    p.add_argument("--maker")
    p.add_argument("--top", type=int, default=40)
    p.set_defaults(func=cmd_find)
    p = sub.add_parser("info", help="one glass, every property with its source")
    p.add_argument("glass")
    p.add_argument("--maker")
    p.set_defaults(func=cmd_info)
    p = sub.add_parser("n", help="index at wavelengths (nm), optionally at "
                       "another temperature / pressure")
    p.add_argument("glass")
    p.add_argument("wavelengths_nm", type=float, nargs="+")
    p.add_argument("--maker")
    p.add_argument("--temperature", "-T", type=float,
                   help="glass and air temperature, C (default: catalog)")
    p.add_argument("--pressure", type=float,
                   help="air pressure, Pa (default 101325; 0 = vacuum)")
    p.add_argument("--absolute", action="store_true",
                   help="absolute index (vacuum) instead of relative to air")
    p.set_defaults(func=cmd_n)
    p = sub.add_parser("dndt", help="mean dn/dT over a temperature interval")
    p.add_argument("glass")
    p.add_argument("wavelengths_nm", type=float, nargs="+")
    p.add_argument("--t1", type=float, default=20.0)
    p.add_argument("--t2", type=float, default=40.0)
    p.add_argument("--relative", action="store_true",
                   help="relative to air at normal pressure (default absolute)")
    p.add_argument("--maker")
    p.set_defaults(func=cmd_dndt)
    p = sub.add_parser("search", help="rank glasses against requirements")
    p.add_argument("--nd", help="LO:HI")
    p.add_argument("--vd", help="LO:HI")
    p.add_argument("--density", help="LO:HI (g/cm3)")
    p.add_argument("--cte", help="LO:HI (1e-6/K)")
    p.add_argument("--dndt-max", type=float,
                   help="max |dn/dT|, d line, 20/40 C (1e-6/K)")
    p.add_argument("--band", action="append",
                   help="transmission band LO:HI (um); repeat for several "
                        "bands that must all be met (transmission_pct is "
                        "then the worst band)")
    p.add_argument("--tmin", type=float,
                   help="min transmission (%%), in every band")
    p.add_argument("--require-band-data", action="store_true",
                   help="remove glasses with no transmission value in a "
                        "band, instead of listing them as missing")
    p.add_argument("--mode", default="Average",
                   choices=["Average", "Minimum", "Entire range"])
    p.add_argument("--thickness", type=float, default=10.0,
                   help="sample thickness for transmission (mm)")
    p.add_argument("--basis", default="internal",
                   choices=["internal", "external"],
                   help="what transmission means, for every glass alike: "
                        "internal (bulk only, as makers list it; default) or "
                        "external (an uncoated blank: reflection at both "
                        "surfaces included, calculated)")
    p.add_argument("--maker", nargs="*")
    p.add_argument("--preferred", action="store_true",
                   help="only the makers' preferred glasses")
    p.add_argument("--include-obsolete", action="store_true")
    p.add_argument("--include-mirrors", action="store_true",
                   help="include glasses known only from third-party mirrors "
                        "of unknown date (hidden by default)")
    p.add_argument("--all-temperatures", action="store_true",
                   help="include crystal measurements made away from room "
                        "temperature (15-30 C); hidden by default")
    p.add_argument("--all-pages", action="store_true",
                   help="list every published measurement of a crystal, not "
                        "only its best-ranked one")
    p.add_argument("--n-ref", type=float, metavar="NM",
                   help="wavelength (nm) at which materials with no catalog "
                        "n_d (crystals, IR materials) are judged and shown; "
                        "default: the centre of the first --band, else the "
                        "d line")
    p.add_argument("--require-data", action="store_true")
    p.add_argument("--top", type=int, default=20)
    p.add_argument("--columns", help="extra columns, comma-separated "
                                     "(see `glassmatch columns`)")
    p.add_argument("--where", action="append", metavar="COL=LO:HI",
                   help="range filter on any column; repeatable. Maker-scale "
                        "columns (chemical classes, abrasion, grindability) "
                        "need the maker: COL@MAKER=LO:HI")
    p.add_argument("--sort", help="sort by this column (ascending)")
    p.add_argument("--desc", action="store_true", help="sort descending")
    p.add_argument("--wavelength", type=float, default=1064.0,
                   help="wavelength (nm) for n_at, dn_dlambda, group_index, gvd")
    p.add_argument("--csv", help="write the results to this CSV file")
    p.set_defaults(func=cmd_search)
    p = sub.add_parser("alternatives", help="what to use instead of a glass, "
                       "crystal or IR material, and how each differs")
    p.add_argument("glass", nargs="+",
                   help="id, name, glass code or crystal; obsolete ones too. "
                        "Several, or a file (.txt, .csv, .zmx, .seq, .json) that "
                        "names them, are answered as one list")
    p.add_argument("--but", nargs="+", metavar="GOAL", default=[],
                   help="only what improves on the original: lighter, cheaper, "
                        "clearer (transmission in the band), uv, low-cte, "
                        "low-dndt, low-tg, acid-resistant, alkali-resistant, "
                        "climate-resistant, stain-resistant (by classes of one "
                        "test; makers that test differently are unknown), "
                        "easier-supply (as the makers state it); several must "
                        "all be met. GOAL=AMOUNT sets the least improvement, "
                        "e.g. lighter=0.5 (g/cm3) or acid-resistant=2 (classes)")
    p.add_argument("--maker", help="maker of the original, if the name is shared; "
                                  "for a list, of the names several makers share")
    p.add_argument("--band", default="auto",
                   help="where index and dispersion are compared: Visible (n_d, "
                        "V_d), NIR, SWIR, MWIR, LWIR or SHORT:MID:LONG in nm; "
                        "default: chosen from the material, and stated")
    p.add_argument("--tol-n", type=float, help="index limit (default 0.01; "
                                               "0.05 past 2.5 um)")
    p.add_argument("--tol-v", type=float, help="V limit (default 3 for V_d, 5 %% "
                                               "of V in other bands, 25 %% past 2.5 um)")
    p.add_argument("--thickness", type=float, default=10.0,
                   help="sample thickness for transmission (mm)")
    p.add_argument("--other-makers", action="store_true",
                   help="leave out the original's own maker")
    p.add_argument("--include-mirrors", action="store_true",
                   help="also materials known only from third-party mirrors of "
                        "unknown date")
    p.add_argument("--include-obsolete", action="store_true")
    p.add_argument("--top", type=int,
                   help="alternatives to print (default 15; 3 each for a list)")
    p.add_argument("--csv", help="write every alternative, every column")
    p.set_defaults(func=cmd_alternatives)
    sub.add_parser("columns", help="every sortable column, with its meaning"
                   ).set_defaults(func=cmd_columns)
    p = sub.add_parser("n2", help="nonlinear index n2 measurements (crystals)")
    p.add_argument("--material", help="e.g. CaF2, SiO2, ZnSe")
    p.set_defaults(func=cmd_n2)
    p = sub.add_parser("lens", help="first-order analysis of a lens file "
                       "(.json .csv .zmx .seq)")
    p.add_argument("file")
    p.add_argument("--temperature", "-T", type=float,
                   help="also the thermal focus shift from 20 C to T")
    p.add_argument("--allow-cte-extrapolation", action="store_true",
                   help="outside -30/+70 C, extrapolate the catalog CTEs "
                        "linearly (labelled) instead of refusing")
    p.add_argument("--mount-cte", type=float, default=23.6,
                   help="mount CTE, 1e-6/K (default 23.6, aluminium 6061)")
    p.add_argument("--design-band",
                   help="trace at another band: a preset (NIR, SWIR, MWIR, "
                        "LWIR) or SHORT:MID:LONG in nm; default visible F/d/C/g")
    p.set_defaults(func=cmd_lens)
    p = sub.add_parser("replace", help="rank replacements for a glass in a "
                       "lens design (default: its obsolete glasses)")
    p.add_argument("file")
    p.add_argument("glass", nargs="?")
    p.add_argument("--maker")
    p.add_argument("--resolve-surface", type=int,
                   help="re-solve this surface's curvature (1-based) to keep "
                        "the EFL")
    p.add_argument("--tol-nd", type=float, default=0.03)
    p.add_argument("--tol-vd", type=float, default=8.0)
    p.add_argument("--efl-tol", type=float, default=1.0,
                   help="max EFL change, %% (without --resolve-surface)")
    p.add_argument("--temperature", "-T", type=float,
                   help="also compare the thermal focus shift at T")
    p.add_argument("--mount-cte", type=float, default=23.6)
    p.add_argument("--allow-cte-extrapolation", action="store_true",
                   help="outside -30/+70 C, extrapolate the catalog CTEs "
                        "linearly (labelled) instead of refusing")
    p.add_argument("--include-mirrors", action="store_true",
                   help="also consider glasses known only from third-party "
                        "mirrors of unknown date")
    p.add_argument("--all-statuses", action="store_true",
                   help="include obsolete glasses as candidates")
    p.add_argument("--top", type=int, default=15)
    p.add_argument("--csv", action="store_true")
    p.add_argument("--mode", choices=("element", "curvatures"), default="element",
                   help="element (default): each replaced element keeps its "
                        "own power; curvatures: every curvature kept")
    p.add_argument("--use", metavar="NEW_GLASS",
                   help="write the design with this replacement (needs -o)")
    p.add_argument("--use-maker")
    p.add_argument("-o", "--output",
                   help="with --use: the file to write (same format as the "
                        "input, only changed lines touched; or .json)")
    p.add_argument("--design-band",
                   help="trace at another band: a preset (NIR, SWIR, MWIR, "
                        "LWIR) or SHORT:MID:LONG in nm; default visible F/d/C/g")
    p.add_argument("--tol-v-pct", type=float, default=25.0,
                   help="with --design-band: V_band window, %% of the "
                        "replaced glass's value")
    p.set_defaults(func=cmd_replace)
    p = sub.add_parser("audit", help="find obsolete glasses in a folder of "
                       "lens files and rank replacements")
    p.add_argument("directory")
    p.add_argument("--mode", choices=("element", "curvatures"), default="element")
    p.add_argument("--tol-nd", type=float, default=0.03)
    p.add_argument("--tol-vd", type=float, default=8.0)
    p.add_argument("--top", type=int, default=3)
    p.add_argument("--csv", help="write every candidate to this CSV")
    p.add_argument("--design-band",
                   help="trace at another band: a preset (NIR, SWIR, MWIR, "
                        "LWIR) or SHORT:MID:LONG in nm; default visible F/d/C/g")
    p.add_argument("--tol-v-pct", type=float, default=25.0,
                   help="with --design-band: V_band window, %% of the "
                        "replaced glass's value")
    p.set_defaults(func=cmd_audit)
    p = sub.add_parser("band", help="n, V and P in any wavelength band "
                       "(e.g. LWIR), from verified fits")
    p.add_argument("--preset", default="LWIR",
                   help="Visible, NIR, SWIR, MWIR or LWIR (default LWIR)")
    p.add_argument("--triad", type=float, nargs=3, metavar=("SHORT", "MID", "LONG"),
                   help="your own wavelengths, nm")
    p.add_argument("--top", type=int, default=40)
    p.add_argument("--include-mirrors", action="store_true")
    p.add_argument("--include-obsolete", action="store_true")
    p.add_argument("--all-temperatures", action="store_true",
                   help="include crystal measurements away from room temperature")
    p.add_argument("--csv")
    p.set_defaults(func=cmd_band)
    p = sub.add_parser("melt", help="glasses of production lots from melt "
                       "certificates: fit, compare a lens, export")
    p.add_argument("certificates", nargs="+",
                   help="CSV (glass,lot,line,n[,accuracy,temperature_c,maker]) "
                        "or JSON melt certificate files")
    p.add_argument("--lens", help="compare this design with its catalog "
                   "glasses against the same design with the lots")
    p.add_argument("--temperature", "-T", type=float,
                   help="with --lens: also the thermal focus shift to T")
    p.add_argument("--mount-cte", type=float, default=23.6)
    p.add_argument("--agf", help="write the lots as a Zemax .agf catalog")
    p.add_argument("--codev", help="write the lots as a CODE V private catalog")
    p.set_defaults(func=cmd_melt)
    p = sub.add_parser("export-codev", help="write glasses as a CODE V "
                       "private catalog (.seq)")
    p.add_argument("glasses", nargs="+")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--wavelengths", type=float, nargs="+",
                   help="nm (default: t C d e F g h lines)")
    p.set_defaults(func=cmd_export_codev)
    p = sub.add_parser("export-agf", help="write glasses as a Zemax .agf")
    p.add_argument("glasses", nargs="+")
    p.add_argument("-o", "--output", required=True)
    p.set_defaults(func=cmd_export_agf)
    sub.add_parser("check", help="verify the data against MANIFEST.json"
                   ).set_defaults(func=cmd_check)
    return ap


def main(argv=None) -> int:
    # Labels use symbols (−, γ, ³) a legacy Windows console code page cannot
    # print; degrade them rather than crash.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    sys.exit(main())
