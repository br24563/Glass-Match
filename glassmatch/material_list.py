"""Alternatives for a whole list of materials: a parts list, or the glasses
of a lens file, answered in one go (glassmatch.alternatives).

* A list is one name per line, a table with a heading for the material (and
  perhaps the maker), or a .zmx, .seq or .json lens file.
* A name means what glassmatch.lookup says it means. One that means nothing,
  or several materials, is reported with the choices; it is never guessed and
  does not stop the rest. A material named twice is answered once.
* Every answer is the one a single search gives with the same settings. In
  the automatic band each material is compared in its own, which is stated.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from glassmatch import alternatives as alt
from glassmatch import goals as gm_goals
from glassmatch import lens, lookup

FILE_TYPES = ("txt", "csv", "tsv", "zmx", "seq", "json")
LENS_TYPES = ("zmx", "seq", "json")
MAX_NAMES = 500
# Headings, compared without case, spaces or punctuation. The first of these
# that is there wins: in a parts list "name" is often the part's.
NAME_HEADINGS = ("glassid", "glass", "glassname", "glasstype", "material",
                 "materialname", "opticalmaterial", "name")
MAKER_HEADINGS = ("maker", "manufacturer", "manufacturerid", "glassmaker",
                  "catalog", "catalogue")
NO_MATERIAL = ("", "AIR", "MIRROR", "REFL", "NONE")      # REFL: CODE V's mirror


class ListError(ValueError):
    """The list as a whole cannot be read."""


@dataclass(frozen=True)
class Entry:
    name: str
    maker: str = ""                 # stated beside the name
    catalogs: tuple = ()            # a lens file's: settle a shared name
    from_lens: bool = False


@dataclass
class Found:
    glass_id: str
    asked: list                     # the names it was asked for by
    result: alt.Alternatives


@dataclass
class Problem:
    asked: str
    reason: str
    choices: list = field(default_factory=list)     # glass_ids


@dataclass
class ListAnswer:
    found: list
    problems: list
    settings: str                   # in words
    originals: dict                 # glass_id -> glass, maker, status


# --- reading ----------------------------------------------------------------

def _heading(cell) -> str:
    return re.sub(r"[^a-z]", "", str(cell).lower())


def _entries(entries: list) -> list:
    out = list(dict.fromkeys(e for e in entries if e.name.upper() not in NO_MATERIAL))
    if not out:
        raise ListError("there are no names in the list")
    if len(out) > MAX_NAMES:
        raise ListError(f"the list has {len(out)} names; at most {MAX_NAMES} "
                        "are answered at once")
    return out


def read_text(text: str) -> list:
    """Entries of a pasted list or a text / CSV file."""
    lines = [ln for ln in text.lstrip("\ufeff").splitlines()
             if ln.strip() and not ln.lstrip().startswith("#")]
    if not lines:
        raise ListError("there are no names in the list")
    try:
        tables = [list(csv.reader(lines, delimiter=d)) for d in (",", ";", "\t")]
    except csv.Error as e:
        raise ListError(f"this cannot be read as a list ({e})") from None
    for rows in tables:
        heads = [_heading(c) for c in rows[0]]
        at = next((heads.index(h) for h in NAME_HEADINGS if h in heads), None)
        if at is None:
            continue
        by = next((heads.index(h) for h in MAKER_HEADINGS if h in heads), None)

        def cell(row, i) -> str:
            return row[i].strip() if i is not None and i < len(row) else ""
        return _entries([Entry(cell(r, at), cell(r, by)) for r in rows[1:]])
    if len(lines) > 1 and any(len({len(r) for r in rows}) == 1 and len(rows[0]) > 1
                              for rows in tables):
        raise ListError("this looks like a table, but no column is headed glass, "
                        "material or name: name the column, or give one name "
                        "per line")
    return _entries([Entry(ln.strip()) for ln in lines])


def read_file(name: str, data: bytes) -> list:
    """Entries of a file, by its extension: a lens file or a list."""
    fmt = Path(name).suffix.lstrip(".").lower()
    try:
        text, _ = lens.file_text(data)
    except UnicodeDecodeError:
        raise ListError(f"{name} is damaged or cut short: it starts as UTF-16 "
                        "text but does not read as such") from None
    if fmt not in LENS_TYPES:
        return read_text(text)
    try:
        names = lens.glass_names(text, fmt)
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise ListError(f"{name} is not a lens file that can be read ({e})") from None
    return _entries([Entry(n.strip(), catalogs=tuple(map(str, makers)), from_lens=True)
                     for n, makers in names])


# --- names ------------------------------------------------------------------

def _resolve(db, e: Entry, makers: dict, maker: str | None) -> str:
    """glass_id; lookup.Unresolved when it is not one material."""
    if e.from_lens:
        if e.name.startswith("___BLANK") or re.fullmatch(r"[\d.]+:[\d.]+", e.name):
            raise lookup.Unresolved(f"{e.name!r} is a model glass (n_d and V_d "
                                    "only), not a material")
        try:                        # names as lens files write them
            return lens.resolve_glass(db, e.name, e.catalogs)
        except lens.PrescriptionError:
            pass                    # the lookup says what it could be
    if e.maker:
        known = makers.get(e.maker.upper())
        if known is None:
            hits = lookup.find(db, e.name)
            raise lookup.Unresolved(f"no maker {e.maker!r} in the database",
                                    hits["glass_id"])
        return lookup.resolve(db, e.name, known)
    try:
        return lookup.resolve(db, e.name)
    except lookup.Unresolved as several:
        if maker and several.choices:
            try:
                return lookup.resolve(db, e.name, maker)
            except lookup.Unresolved:
                raise several from None
        raise


def _in_words(band, limits, goals, same_maker, include_mirrors, include_obsolete,
              thickness_mm) -> str:
    from glassmatch import band as gm_band
    where = ("chosen for each material" if isinstance(band, str)
             else "visible, n_d and V_d" if band is None
             else gm_band.triad_label(tuple(band)))
    limits = limits or {}
    return "; ".join([
        f"compared over: {where}",
        *(f"{label} limit " + (f"{limits[k]:g}" if k in limits else "automatic")
          for k, label in (("n", "index"), ("v", "V"))),
        "goals: " + (", ".join(
            f"{gm_goals.GOALS[n].label} better by {step:g} {gm_goals.GOALS[n].unit}"
            for n, step in goals.items()) or "none"),
        f"same maker {'included' if same_maker else 'left out'}",
        f"mirror-only data {'included' if include_mirrors else 'left out'}",
        f"obsolete {'included' if include_obsolete else 'left out'}",
        f"transmission is internal, at {thickness_mm:g} mm"])


def find_for_list(db, entries: list, maker: str | None = None, *, band="auto",
                  limits: dict | None = None, goals=None, same_maker: bool = True,
                  include_mirrors: bool = False, include_obsolete: bool = False,
                  thickness_mm: float = 10.0) -> ListAnswer:
    """Alternatives to every entry, in the list's order. maker settles the
    names several makers share; the rest are alternatives.find_alternatives'
    settings, the same for all."""
    shared = alt.Shared(db, thickness_mm)
    s = shared.summary
    makers = {str(k).upper(): m for c in ("manufacturer_id", "manufacturer")
              for k, m in zip(s[c], s["manufacturer_id"])}
    goals = gm_goals.parse(goals)
    found, problems = {}, {}
    for e in entries:
        asked = f"{e.name} ({e.maker})" if e.maker else e.name
        try:
            gid = _resolve(db, e, makers, maker)
        except lookup.Unresolved as why:
            problems.setdefault(asked, Problem(asked, why.reason, why.choices))
            continue
        if gid not in found:
            found[gid] = Found(gid, [], alt.find_alternatives(
                db, gid, band, limits, include_mirrors=include_mirrors,
                include_obsolete=include_obsolete, same_maker=same_maker,
                thickness_mm=thickness_mm, goals=goals, shared=shared))
        if asked not in found[gid].asked:
            found[gid].asked.append(asked)
    return ListAnswer(
        list(found.values()), list(problems.values()),
        _in_words(band, limits, goals, same_maker, include_mirrors,
                  include_obsolete, thickness_mm),
        s.loc[list(found), ["glass", "manufacturer_id", "status"]].to_dict("index"))


# --- tables -----------------------------------------------------------------

def _note(result) -> str:
    """Why nothing is inside the limits, and what would add something."""
    if result.suggestions:
        return result.suggestions[0].text
    return result.reason


def _inside(result) -> pd.DataFrame:
    """Alternatives inside the limits and known to meet the goals."""
    t = result.table
    if t.empty:
        return t
    t = t[t["within_limits"].astype(bool)]
    return t[t["goals"] == "met"] if result.goals else t


def summary(answer: ListAnswer) -> pd.DataFrame:
    """One row per material. The best alternative is the first one listed
    inside the limits (that meets the goals); there may be none."""
    rows = []
    for f in answer.found:
        t, inside = f.result.table, _inside(f.result)
        best = inside.iloc[0] if len(inside) else None
        said = t[t["cross_reference"] != ""] if len(t) else t
        o = answer.originals[f.glass_id]
        rows.append({
            "asked for": ", ".join(f.asked), "glass_id": f.glass_id,
            "status": o["status"],
            "best alternative": "" if best is None else best["glass"],
            "its maker": "" if best is None else best["manufacturer_id"],
            "closeness": float("nan") if best is None else best["score"],
            "differs in": "" if best is None else best["differs"],
            "inside limits": len(inside),
            "makers' cross-references": "; ".join(
                f"{g} ({m}): " + re.sub(r" \([A-Z][A-Z0-9-]+\)", "", x) for g, m, x in
                zip(said["glass"], said["manufacturer_id"], said["cross_reference"])),
            "compared over": f.result.band_label,
            "if none": _note(f.result) if best is None else ""})
    return pd.DataFrame(rows, columns=[
        "asked for", "glass_id", "status", "best alternative", "its maker",
        "closeness", "inside limits", "differs in", "if none",
        "makers' cross-references", "compared over"])


def listing(answer: ListAnswer, top: int) -> pd.DataFrame:
    """Up to `top` alternatives of each material, in one table."""
    rows = []
    for f in answer.found:
        for _, a in f.result.table.head(top).iterrows():
            rows.append({
                "original": answer.originals[f.glass_id]["glass"],
                "alternative": a["glass"], "maker": a["manufacturer_id"],
                "status": a["status"], "closeness": a["score"],
                "limits": "inside" if a["within_limits"] else "outside",
                **({"gains": a["gains"] if a["goals"] == "met" else a["goals"],
                    "trade-offs": a["trade_offs"]} if f.result.goals else {}),
                "Δn": a["d_n"], "ΔV": a["d_v"], "differs in": a["differs"],
                "supply": a["supply"], "maker's cross-reference": a["cross_reference"]})
    return pd.DataFrame(rows)


# property -> its heading in the file, with the unit
_HEADINGS = {"n": "index", "v": "V", "p": "partial dispersion",
             "transmission": "transmission (%, internal)",
             "density": "density (g/cm³)", "cte": "CTE (1e-6/K)",
             "dn_dt": "dn/dT (1e-6/K)", "tg": "T_g (°C)"}


def everything(answer: ListAnswer) -> pd.DataFrame:
    """One row per original and alternative, and one for each material or
    name without any: the whole answer, to save and send."""
    from glassmatch import __version__
    from glassmatch.manifest import data_version
    rows = []
    for f in answer.found:
        r, o = f.result, answer.originals[f.glass_id]
        note = "" if len(_inside(r)) else "; ".join(
            [r.reason, *(s.text for s in r.suggestions)])
        original = {
            "asked for": ", ".join(f.asked), "original": o["glass"],
            "original id": f.glass_id, "original maker": o["manufacturer_id"],
            "original status": o["status"], "compared over": r.band_label,
            "index limit": r.limits["n"], "V limit": r.limits["v"], "note": note,
            **{f"original {h}": r.original.get(p) for p, h in _HEADINGS.items()},
            "original index basis": r.original.get("n_basis"),
            "original transmission basis": r.original.get("transmission_basis")}
        if r.table.empty:
            rows.append(original)
        for rank, (_, a) in enumerate(r.table.iterrows(), 1):
            rows.append({
                **original, "rank": rank, "alternative": a["glass"],
                "alternative id": a["glass_id"], "maker": a["manufacturer_id"],
                "status": a["status"], "class": a["material_class"],
                "closeness (0-100)": a["score"],
                "inside limits": "yes" if a["within_limits"] else "no",
                f"properties compared (of {len(alt.PROPERTIES)})": a["n_compared"],
                **({"goals": a["goals"],
                    "best trade-off": "yes" if a["best_trade_off"] else "no",
                    "gains": a["gains"], "trade-offs": a["trade_offs"]}
                   if r.goals else {}),
                **{k: v for p, h in _HEADINGS.items()
                   for k, v in ((h, a[p]), (f"{h} difference", a[f"d_{p}"]))},
                "differs in": a["differs"],
                gm_goals.not_compared_heading(r.goals): a["not_compared"],
                "maker's cross-reference": a["cross_reference"], "supply": a["supply"],
                "relative cost (maker's own scale)": a["relative_cost"],
                "index basis": a["n_basis"],
                "transmission basis": a["transmission_basis"]})
    for p in answer.problems:
        rows.append({"asked for": p.asked, "note": explain(p)})
    # A column's place is where the fullest row has it.
    order = list(max(rows, key=len)) if rows else []
    order += [c for row in rows for c in row if c not in order]
    t = pd.DataFrame(rows, columns=list(dict.fromkeys(order)))
    for c in t.columns:
        if t[c].dtype == "float64":
            t[c] = t[c].round(6)
    for c in ("rank", f"properties compared (of {len(alt.PROPERTIES)})"):
        if c in t.columns:
            t[c] = t[c].astype("Int64")
    return t.assign(**{"settings": answer.settings, "data version": data_version(),
                       "GlassMatch version": __version__})


def explain(p: Problem) -> str:
    """A problem in words, with every choice named in it."""
    left = [c for c in p.choices if c not in p.reason]
    return p.reason + ("; it could be " + ", ".join(left[:12])
                       + (" ..." if len(left) > 12 else "")
                       if left and "..." not in p.reason else "")


def to_csv(answer: ListAnswer) -> bytes:
    """`everything` as a file. The mark at the start tells Excel it is UTF-8."""
    return everything(answer).to_csv(index=False).encode("utf-8-sig")
