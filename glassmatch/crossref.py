"""What a maker states about a pair in data/normalized/equivalents.csv.

Makers publish cross-reference tables with different claims. HIKARI and OHARA
Corporation list "similar glass types"; CDGM lists glasses of a similar glass
code and says their composition differs; OHARA's web page compares types and
codes without saying on what basis. A match of codes says only that n_d and
V_d are close, so it is never worded as a stated equivalent. The `relation`
column keeps this; everything that shows it goes through `describe`.
"""
from __future__ import annotations

SIMILAR, COMPARED, CODE, REVIEWED = "similar", "compared", "code", "reviewed"
# kind -> relation as stored. The stronger statement comes first.
RELATIONS = {
    SIMILAR: "similar glass (manufacturer cross-reference)",
    COMPARED: "in the maker's comparative table (basis not stated)",
    CODE: "similar glass code (manufacturer index)",
}
KINDS = tuple(RELATIONS)
IN_BRACKETS = "; in brackets, meaning not stated"
_SHORT = {SIMILAR: "similar glass", COMPARED: "in comparative table",
          CODE: "glass code match only", REVIEWED: "near-equivalent, reviewed"}


def relation(kind: str, in_brackets: bool) -> str:
    return RELATIONS[kind] + (IN_BRACKETS if in_brackets else "")


def bracketed(text: str) -> bool:
    return str(text).endswith(IN_BRACKETS)


def kind(text: str) -> str:
    """SIMILAR, COMPARED or CODE; REVIEWED for a maintainer's own pair."""
    base = str(text).removesuffix(IN_BRACKETS)
    return next((k for k, r in RELATIONS.items() if r == base), REVIEWED)


def describe(text: str, source_id: str) -> str:
    """'glass code match only, in brackets (CDGM-PDF-2026-09)'."""
    return (_SHORT[kind(text)] + (", in brackets" if bracketed(text) else "")
            + f" ({source_id})")


def distinct_pairs(equivalents) -> int:
    """How many different pairs: one two makers state, or state the other way
    round, counts once."""
    if equivalents is None or equivalents.empty:
        return 0
    return len({frozenset(p) for p in zip(equivalents["glass_id_a"],
                                          equivalents["glass_id_b"])})


def partners(equivalents, glass_id: str) -> dict:
    """glass_id -> everything makers state about it and the given glass."""
    order = [*KINDS, REVIEWED]
    said = {}
    if equivalents is None or equivalents.empty:
        return {}
    e = equivalents[(equivalents["glass_id_a"] == glass_id)
                    | (equivalents["glass_id_b"] == glass_id)]
    for a, b, rel, src in zip(e["glass_id_a"], e["glass_id_b"], e["relation"],
                              e["source_id"]):
        said.setdefault(b if a == glass_id else a, set()).add(
            (order.index(kind(rel)), bracketed(rel), describe(rel, src)))
    return {g: "; ".join(t for *_, t in sorted(s)) for g, s in said.items()}
