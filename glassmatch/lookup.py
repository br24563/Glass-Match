"""Finding a material by what an engineer types.

A glass is asked for by its catalog name ('N-BK7', 'NBK7'), its six-digit
glass code ('517642'), or - for a crystal - the material ('fused silica',
'sapphire', 'CaF2'). `find` returns every match with how it matched;
`resolve` returns the one glass a query means, and refuses (LookupError,
listing the candidates) when it means several. Nothing is guessed: a glass
code shared by five makers' glasses is five matches, not the first of them.

Match kinds, in the order they are tried. `resolve` stops at the first kind
with any hit; `find(every_kind=True)` (the `glassmatch find` command) lists
the hits of every kind, so 'CaF2' shows a catalog entry of that name and
every literature measurement of the crystal:

  id        the glass_id itself
  name      the catalog name, ignoring case
  name~     the name ignoring hyphens and spaces (CODE V writes 'NBK7')
  code      the glass code: the first six digits, n_d then V_d
            ('517642' = n_d 1.517, V_d 64.2; '517642.251' is accepted)
  material  a crystal's material: its formula ('CaF2'), its name
            ('calcium fluoride') or a common name ('fluorite') - every
            literature measurement of it
  contains  the query is part of the name (find only; never resolved)

Material names are not a hand-kept list: they are read from the database -
the formula in each literature page's id and the names in its family
('Silicon dioxide (fused silica / quartz)').
"""
from __future__ import annotations

import re

import pandas as pd

KINDS = ("id", "name", "name~", "code", "material", "contains")
COLUMNS = ["glass_id", "glass", "manufacturer_id", "status", "data_tier",
           "nd", "vd", "match"]


class Unresolved(LookupError):
    """A query that means no material, or several. `reason` says which,
    `choices` are the ids it could mean (or whose names contain it)."""

    def __init__(self, reason: str, choices=(), hint: str = ""):
        super().__init__(reason + hint)
        self.reason, self.choices = reason, list(choices)


def _squash(text) -> str:
    return re.sub(r"[\s\-_]+", "", str(text or "")).upper()


def _material_names(db) -> dict:
    """lower-case material name -> family, for the literature crystal pages."""
    cache = db.__dict__.get("_material_names")
    if cache is not None:
        return cache
    out = {}
    g = db.glasses[db.glasses["manufacturer_id"] == "RII"]
    for gid, fam in zip(g["glass_id"].astype(str), g["glass_family"].astype(str)):
        names = {fam}
        m = re.fullmatch(r"(.+?)\s*\((.+)\)", fam)
        if m:
            names.add(m.group(1))
            names.update(p for p in m.group(2).split("/"))
        parts = gid.split("-")
        if len(parts) >= 2:
            names.add(parts[1])                 # the formula: RII-CAF2-...
        for n in names:
            n = n.strip().lower()
            if n:
                out.setdefault(n, fam)
    db.__dict__["_material_names"] = out
    return out


def _codes(db) -> pd.Series:
    """glass_id -> six-digit glass code (str), where the catalog gives one."""
    cache = db.__dict__.get("_glass_codes")
    if cache is None:
        p = db.properties
        p = p[p["property"] == "glass_code"]
        code = p["value"].astype(str).str.extract(r"^(\d{6})")[0]
        cache = pd.Series(code.to_numpy(), index=p["glass_id"].astype(str)).dropna()
        cache = cache[~cache.index.duplicated()]
        db.__dict__["_glass_codes"] = cache
    return cache


def glass_code_of(query: str) -> str | None:
    """The six-digit code a query states ('517642', '517642.251',
    '517/642'), or None when it is not a glass code."""
    m = re.fullmatch(r"\s*(\d{3})[/ ]?(\d{3})(?:\.\d+)?\s*", str(query))
    return m.group(1) + m.group(2) if m else None


def find(db, query: str, maker: str | None = None,
         every_kind: bool = False) -> pd.DataFrame:
    """The materials `query` can mean (see the module docstring): the hits
    of the first kind that has any, or with every_kind those of every kind
    ('contains' only when nothing else matched). Kinds in order, then
    buyable before obsolete, then by id. Column `match` says how each
    matched. Empty when nothing does."""
    s = db.summary_frame()
    for c in ("data_tier",):
        if c not in s.columns:
            s = s.assign(**{c: ""})
    if maker:
        s = s[s["manufacturer_id"].astype(str).str.upper() == str(maker).upper()]
    q = str(query).strip().strip("'\"")
    names = db.glasses.set_index("glass_id")["glass_name"].astype(str)
    name = s["glass_id"].map(names).fillna(s["glass"].astype(str))
    found = []
    for kind in KINDS:
        if kind == "contains" and found:
            break
        if kind == "id":
            hit = s[s["glass_id"].astype(str).str.upper() == q.upper()]
        elif kind == "name":
            hit = s[name.str.upper() == q.upper()]
        elif kind == "name~":
            hit = s[name.map(_squash) == _squash(q)] if _squash(q) else s.iloc[0:0]
        elif kind == "code":
            code = glass_code_of(q)
            hit = (s[s["glass_id"].map(_codes(db)) == code]
                   if code else s.iloc[0:0])
        elif kind == "material":
            fam = _material_names(db).get(q.lower())
            hit = (s[(s["manufacturer_id"] == "RII") & (s["family"] == fam)]
                   if fam else s.iloc[0:0])
        else:
            hit = (s[name.str.upper().str.contains(re.escape(q.upper()))]
                   if len(q) >= 2 else s.iloc[0:0])
        if len(hit):
            found.append(hit.assign(
                match=kind, _kind=KINDS.index(kind),
                _obsolete=(hit["status"] == "obsolete"),
                _mirror=(hit["data_tier"] == "unverified_mirror")))
            if not every_kind:
                break
    if not found:
        return pd.DataFrame(columns=COLUMNS)
    out = pd.concat(found).drop_duplicates("glass_id")
    out = out.sort_values(["_kind", "_obsolete", "_mirror", "glass_id"],
                          kind="stable")
    return out[COLUMNS].reset_index(drop=True)


def resolve(db, query: str, maker: str | None = None) -> str:
    """The one glass_id `query` means. LookupError when nothing matches or
    several do - the message lists the candidates; it never picks one."""
    hits = find(db, query, maker)
    who = f"{query!r}" + (f" from {maker}" if maker else "")
    if hits.empty or hits["match"].iloc[0] == "contains":
        msg = f"no glass named {who}"
        if not hits.empty:
            msg += ("; names containing it: "
                    + ", ".join(hits["glass_id"].head(8))
                    + (" ..." if len(hits) > 8 else ""))
        raise Unresolved(msg, hits["glass_id"])
    if len(hits) > 1:
        kind = hits["match"].iloc[0]
        what = {"code": "is the glass code of", "material": "is measured by",
                }.get(kind, "is ambiguous:")
        raise Unresolved(
            f"{who} {what} {len(hits)} entries - "
            + ", ".join(hits["glass_id"].head(12))
            + (" ..." if len(hits) > 12 else ""), hits["glass_id"],
            " (use an id, or --maker; `glassmatch find` lists them)")
    return str(hits["glass_id"].iloc[0])
