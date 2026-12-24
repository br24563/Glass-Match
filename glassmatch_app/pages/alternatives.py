"""Find Alternatives tab: what to use instead of one material, and how each
differs (glassmatch.alternatives). Shared state arrives in ctx."""
from __future__ import annotations

import streamlit as st

from glassmatch.alternatives import PROPERTIES
from glassmatch.band import PRESETS

AUTO = "Automatic (from the material)"
_VISIBLE = next(iter(PRESETS))
# column in the table -> (heading, number format)
_DELTAS = {"d_n": ("Δn", "%+.5f"), "d_v": ("ΔV", "%+.2f"),
           "d_p": ("ΔP", "%+.4f"),
           "d_transmission": ("ΔT (points)", "%+.1f"),
           "d_density": ("Δdensity (g/cm³)", "%+.2f"),
           "d_cte": ("ΔCTE (1e-6/K)", "%+.1f"),
           "d_dn_dt": ("Δdn/dT (1e-6/K)", "%+.1f"), "d_tg": ("ΔT_g (°C)", "%+.0f")}


def show(ctx, result, key: str):
    """The answer for one material: used here and on Glass Detail."""
    o = result.original
    if o:
        st.caption(
            f"Compared over **{result.band_label}**. Original: "
            + ", ".join(f"{label} {o[p]:.5g}" for p, (label, _w) in PROPERTIES.items()
                        if o[p] == o[p])
            + f". Limits: index ±{result.limits['n']:g}, V ±{result.limits['v']:.3g}. "
              f"Transmission is internal, at {result.thickness_mm:g} mm.")
    if result.reason:
        st.info(result.reason[0].upper() + result.reason[1:] + ".")
    n_mirror = result.hidden.get("mirror", 0)
    if n_mirror:
        st.caption(f"{n_mirror} more inside the limits known only from "
                   "third-party mirrors of unknown date are not listed.")
    if result.table.empty:
        return
    t = result.table.rename(columns={"score": "closeness"})
    t["limits"] = t["within_limits"].map({True: "inside", False: "outside"})
    t["compared"] = t["n_compared"].astype(str) + f" of {len(PROPERTIES)}"
    cols = ["glass", "manufacturer", "status", "closeness", "limits", "differs",
            "compared", *_DELTAS, "not_compared", "supply", "relative_cost",
            "cross_reference", "material_class", "n_basis", "transmission_basis"]
    num = st.column_config.NumberColumn
    st.dataframe(
        t[cols], width="stretch", hide_index=True, key=f"alt_table_{key}",
        column_config={
            **{c: num(head, format=fmt) for c, (head, fmt) in _DELTAS.items()},
            "closeness": num("closeness", format="%.1f", help=(
                "0-100: weighted closeness over the properties both materials "
                "have a value for. Missing ones are not scored.")),
            "limits": st.column_config.TextColumn(
                "limits", help="Inside or outside the index and V limits."),
            "differs": "differs in", "not_compared": "not compared (no data)",
            "relative_cost": num("relative cost", format="%.1f", help=(
                "Relative to each maker's own reference glass; not "
                "comparable across makers.")),
            "cross_reference": "listed as similar by",
            "material_class": "class", "n_basis": "index basis",
            "transmission_basis": "transmission basis"})
    st.caption("Differences are alternative minus original. These are candidates "
               "to review, **not** equivalences: check the maker's datasheet and "
               "melt data before substituting.")
    st.download_button("Download these alternatives (CSV)",
                       result.table.to_csv(index=False),
                       file_name=f"{result.glass_id}_alternatives.csv",
                       mime="text/csv", key=f"dl_alt_{key}")


def render(ctx):
    st.header("Find alternatives")
    st.caption("What could replace a material - an obsolete glass, a crystal, an "
               "IR glass - and how each candidate differs. Index and dispersion "
               "decide what is listed; everything else is shown and flagged, "
               "never hidden.")
    s = ctx.summary
    names = {g: f"{n} - {m} ({st_})" for g, n, m, st_ in
             zip(s["glass_id"], s["glass"], s["manufacturer"], s["status"])}
    ids = list(names)
    start = "SCHOTT-BK7"
    c1, c2 = st.columns([2, 1])
    gid = c1.selectbox("Material to replace", ids, key="alt_glass",
                       index=ids.index(start) if start in names else 0,
                       format_func=names.get,
                       help="Every material in the database, whatever the sidebar "
                            "filters. Type to search.")
    where = c2.selectbox("Compare over", [AUTO, *PRESETS], key="alt_band",
                         help="Visible compares n_d and V_d; another band "
                              "compares n and V there. Automatic takes the "
                              "visible for optical glasses, and for IR materials "
                              "and crystals a band they transmit in.")
    if gid is None:
        return
    c1, c2, c3, c4 = st.columns(4)
    tol_n = c1.number_input("Index limit ±", 0.0001, 5.0, None, 0.001,
                            format="%.4f", key="alt_tol_n", placeholder="automatic",
                            help="Automatic: 0.01, or 0.05 past 2.5 µm.")
    tol_v = c2.number_input("V limit ±", 0.01, 5000.0, None, 0.5, key="alt_tol_v",
                            placeholder="automatic",
                            help="Automatic: 3 for V_d, 5 % of V in other bands, "
                                 "25 % past 2.5 µm.")
    same_maker = c3.checkbox("Same maker too", True, key="alt_same_maker")
    mirrors = c4.checkbox("Mirrors too", ctx.include_mirrors,
                          key="alt_mirrors",
                          help="Materials known only from a third-party mirror of "
                               "unknown date.")
    band = ("auto" if where == AUTO else None if where == _VISIBLE
            else PRESETS[where])
    result = ctx._alternatives(ctx._data_key(), gid, band, tol_n, tol_v,
                               same_maker, mirrors,
                               float(ctx.sample_thickness_mm))
    show(ctx, result, "tab")
