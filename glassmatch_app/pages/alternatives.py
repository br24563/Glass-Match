"""Find Alternatives tab: what to use instead of one material, and how each
differs (glassmatch.alternatives). Shared state arrives in ctx."""
from __future__ import annotations

import streamlit as st

from glassmatch import material_list as ml
from glassmatch.alternatives import PROPERTIES
from glassmatch.band import PRESETS
from glassmatch.goals import (COST_NOTE, GOALS, LABELS, not_compared_heading,
                              notes)

AUTO = "Automatic (from the material)"
_VISIBLE = next(iter(PRESETS))
# column in the table -> (heading, number format)
_DELTAS = {"d_n": ("Δn", "%+.5f"), "d_v": ("ΔV", "%+.2f"),
           "d_p": ("ΔP", "%+.4f"),
           "d_transmission": ("ΔT (points)", "%+.1f"),
           "d_density": ("Δdensity (g/cm³)", "%+.2f"),
           "d_cte": ("ΔCTE (1e-6/K)", "%+.1f"),
           "d_dn_dt": ("Δdn/dT (1e-6/K)", "%+.1f"), "d_tg": ("ΔT_g (°C)", "%+.0f")}


def _apply(suggestion):
    """Set this tab's controls to a glassmatch.relax suggestion."""
    state, new = st.session_state, suggestion.settings
    for k in suggestion.kind.split("+") if "limits" in new else ():
        state[f"alt_tol_{k}"] = new["limits"][k]
    if "goals" in new:
        state["alt_goals"] = list(new["goals"])
        for name, step in new["goals"].items():
            state[f"alt_by_{name}"] = step
    if "include_mirrors" in new:
        state["alt_mirrors"] = True
    if "include_obsolete" in new:
        state["alt_obsolete"] = True


def _show_suggestions(result, key: str, apply: bool):
    """What to change when nothing was found, with a button where the
    controls are on the same tab."""
    if not result.suggestions:
        return
    st.markdown("**To find some, change one of these**"
                + ("" if apply else " on the *Find Alternatives* tab"))
    for s in result.suggestions:
        if not apply:
            st.markdown(f"- {s.text}")
            continue
        text, button = st.columns([5, 1], vertical_alignment="center")
        text.markdown(s.text + ".")
        name = f"{s.kind}_{s.goal}" if s.goal else s.kind
        button.button("Apply", key=f"alt_relax_{key}_{name}", on_click=_apply,
                      args=(s,), help=s.change)


def show(ctx, result, key: str, apply: bool = False):
    """The answer for one material: used here and on Glass Detail. apply:
    this tab's controls are on the page, so a suggestion can set them."""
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
    n_goal = result.hidden.get("goal", 0)
    if n_goal:
        st.caption(f"{n_goal} inside the limits do not meet the goals and are "
                   "not listed.")
    n_mirror = result.hidden.get("mirror", 0)
    if n_mirror:
        st.caption(f"{n_mirror} more inside the limits known only from "
                   "third-party mirrors of unknown date are not listed.")
    _show_suggestions(result, key, apply)
    if result.table.empty:
        return
    t = result.table.rename(columns={"score": "closeness"})
    t["limits"] = t["within_limits"].map({True: "inside", False: "outside"})
    t["compared"] = t["n_compared"].astype(str) + f" of {len(PROPERTIES)}"
    cols = ["glass", "manufacturer", "status", "closeness", "limits", "differs",
            "compared", *_DELTAS, "not_compared", "supply", "relative_cost",
            "cross_reference", "material_class", "n_basis", "transmission_basis"]
    if result.goals:
        t["gains"] = t["gains"].where(t["goals"] == "met", t["goals"])
        t["best_trade_off"] = t["best_trade_off"].map({True: "★", False: ""})
        cols = ["best_trade_off", "glass", "gains", "trade_offs", *cols[1:]]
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
            "differs": "differs in", "not_compared": not_compared_heading(result.goals),
            "best_trade_off": st.column_config.TextColumn("best", help=(
                "★ best trade-off: nothing else listed gains as much and stays "
                "as close to the original.")),
            "trade_offs": st.column_config.TextColumn(
                "trade-offs", help="What gets worse."),
            "relative_cost": num("relative cost", format="%.1f", help=COST_NOTE),
            "cross_reference": st.column_config.TextColumn(
                "maker's cross-reference", help=(
                    "What a maker states about this pair, and the source. A "
                    "glass code match says only that n(d) and V_d are close.")),
            "material_class": "class", "n_basis": "index basis",
            "transmission_basis": "transmission basis"})
    if "cheaper" in result.goals:
        st.caption(COST_NOTE)
    for note in notes(result.goals):
        st.caption(note)
    st.caption("Differences are alternative minus original. These are candidates "
               "to review, **not** equivalences: check the maker's datasheet and "
               "melt data before substituting.")
    st.download_button("Download these alternatives (CSV)",
                       result.table.to_csv(index=False),
                       file_name=f"{result.glass_id}_alternatives.csv",
                       mime="text/csv", key=f"dl_alt_{key}")


def _read_list(where):
    """The entries of a pasted or uploaded list; None when there is none yet
    or it cannot be read (then said)."""
    left, right = where.columns(2)
    text = left.text_area(
        "Materials to replace", key="alt_list", height=170,
        placeholder="N-BK7\nSCHOTT-SF6\nIRG24",
        help="One name per line, or cells copied from a spreadsheet with their "
             "headings (glass or material, and maker if there is one). Ids, "
             "names, glass codes and crystals all work.")
    up = right.file_uploader(
        "... or a file", type=list(ml.FILE_TYPES), key="alt_list_file",
        help="A text or CSV list, or a lens file (.zmx, .seq, .json), whose "
             "glasses are taken. A file is used instead of the pasted list.")
    if up is None and not text.strip():
        st.info("Paste a list of materials, or choose a file.")
        return None
    try:
        return tuple(ml.read_text(text) if up is None
                     else ml.read_file(up.name, up.getvalue()))
    except ml.ListError as e:
        st.error(str(e)[0].upper() + str(e)[1:] + ".")
        return None


def _md(text: str) -> str:
    """Typed text, shown as typed."""
    return "".join("\\" + c if c in "\\`*_{}[]()#+!~<>|$:" else c for c in text)


def show_list(answer):
    """The answer for a list of materials."""
    for p in answer.problems:
        st.warning(f"**{_md(p.asked)}** was not answered: {_md(ml.explain(p))}.")
    if answer.found:
        num = st.column_config.NumberColumn
        st.subheader("Summary")
        s = ml.summary(answer)
        st.dataframe(
            s, width="stretch", hide_index=True,
            key="alt_list_summary",
            column_config={
                "closeness": num("closeness", format="%.1f", help=(
                    "0-100, over the properties both materials have a value for.")),
                "inside limits": num("inside limits", help=(
                    "How many are inside the index and V limits and meet the goals.")),
                "makers' cross-references": st.column_config.TextColumn(help=(
                    "What makers state about the material. A glass code match says "
                    "only that n(d) and V_d are close.")),
                "if none": st.column_config.TextColumn("if none: what would help")})
        none = s[s["if none"] != ""]
        if len(none):
            st.info("**Nothing inside the limits for:**\n\n" + "\n".join(
                f"- {_md(g)}. {_md(why)}." for g, why in
                zip(none["glass_id"], none["if none"])))
        st.subheader("Alternatives to each")
        top = st.number_input("Show at most, for each material", 1, 50, 3,
                              key="alt_list_top")
        st.dataframe(
            ml.listing(answer, int(top)), width="stretch", hide_index=True,
            key="alt_list_all",
            column_config={"closeness": num(format="%.1f"),
                           "Δn": num(format="%+.5f"), "ΔV": num(format="%+.2f")})
        for note in notes(answer.found[0].result.goals):
            st.caption(note)
    st.caption(answer.settings[0].upper() + answer.settings[1:] + ". Differences "
               "are alternative minus original. These are candidates to review, "
               "**not** equivalences: check the maker's datasheet and melt data "
               "before substituting.")
    st.download_button("Download everything (CSV)", ml.to_csv(answer),
                       file_name="alternatives.csv", mime="text/csv",
                       key="dl_alt_list")


def render(ctx):
    st.header("Find alternatives")
    st.caption("What could replace a material - an obsolete glass, a crystal, an "
               "IR glass - and how each candidate differs. Index and dispersion "
               "decide what is listed, along with any goal you set; every other "
               "difference is shown and flagged.")
    s = ctx.summary
    names = {g: f"{n} - {m} ({st_})" for g, n, m, st_ in
             zip(s["glass_id"], s["glass"], s["manufacturer"], s["status"])}
    ids = list(names)
    state = st.session_state
    if ids:
        state.setdefault("alt_glass", "SCHOTT-BK7" if "SCHOTT-BK7" in names else ids[0])
    state.setdefault("alt_list", "")
    # Only one of them is on the page, and Streamlit forgets the other's value
    # unless it is set again.
    for kept in ("alt_glass", "alt_list"):
        if kept in state:
            state[kept] = state[kept]
    several = st.radio("Look for alternatives to", ["One material", "A list"],
                       key="alt_mode", horizontal=True) == "A list"
    list_area = st.container()
    c1, c2 = (None, st.container()) if several else st.columns([2, 1])
    gid = None if several else c1.selectbox(
        "Material to replace", ids, key="alt_glass", format_func=names.get,
        help="Every material in the database, whatever the sidebar filters. "
             "Type to search.")
    where = c2.selectbox("Compare over", [AUTO, *PRESETS], key="alt_band",
                         help="Visible compares n_d and V_d; another band "
                              "compares n and V there. Automatic takes the "
                              "visible for optical glasses, and for IR materials "
                              "and crystals a band they transmit in.")
    if gid is None and not several:
        return
    goals = st.multiselect(
        "But it must be (optional)", list(GOALS), key="alt_goals",
        format_func=LABELS.get, placeholder="e.g. lighter",
        help="Lists only materials that improve on the original in all of "
             "these, with what each one costs you elsewhere. Those with no data "
             "for a goal, or tested in another way, are listed last, as unknown.")
    amounts = {}
    for col, name in zip(st.columns(max(4, len(goals))), goals):
        g = GOALS[name]
        # Its default goes through the state, which _apply also sets.
        st.session_state.setdefault(f"alt_by_{name}", g.step)
        amounts[name] = col.number_input(
            f"{g.short} by at least", g.step / 100, 1000.0,
            step=g.step, format=f"%.{max(g.decimals, 1)}f", key=f"alt_by_{name}",
            help=f"The least improvement that counts, in {g.unit}.")
    c1, c2 = st.columns(2)
    tol_n = c1.number_input("Index limit ±", 0.0001, 5.0, None, 0.001,
                            format="%.4f", key="alt_tol_n", placeholder="automatic",
                            help="Automatic: 0.01, or 0.05 past 2.5 µm.")
    tol_v = c2.number_input("V limit ±", 0.01, 5000.0, None, 0.5, key="alt_tol_v",
                            placeholder="automatic",
                            help="Automatic: 3 for V_d, 5 % of V in other bands, "
                                 "25 % past 2.5 µm.")
    c3, c4, c5 = st.columns(3)
    same_maker = c3.checkbox("Same maker too", True, key="alt_same_maker")
    mirrors = c4.checkbox("Mirrors too", ctx.include_mirrors,
                          key="alt_mirrors",
                          help="Materials known only from a third-party mirror of "
                               "unknown date.")
    obsolete = c5.checkbox("Obsolete too", False, key="alt_obsolete",
                           help="Materials that are no longer made.")
    band = ("auto" if where == AUTO else None if where == _VISIBLE
            else PRESETS[where])
    if several:
        entries = _read_list(list_area)
        if entries:
            show_list(ctx._alternatives_for_list(
                ctx._data_key(), entries, band,
                tuple((k, v) for k, v in (("n", tol_n), ("v", tol_v)) if v is not None),
                tuple(amounts.items()), same_maker=same_maker,
                include_mirrors=mirrors, include_obsolete=obsolete,
                thickness_mm=float(ctx.sample_thickness_mm)))
        return
    result = ctx._alternatives(ctx._data_key(), gid, band, tol_n, tol_v,
                               same_maker, mirrors,
                               float(ctx.sample_thickness_mm),
                               tuple(amounts.items()), obsolete)
    show(ctx, result, "tab", apply=True)
