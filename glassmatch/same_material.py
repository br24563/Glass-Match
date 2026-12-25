"""Which entries of the database are one material.

An entry is one source's figures; a material can have several. Entries are
one material only on what they state - never because their indices are close,
which is what two different materials can be and what alternatives are for:

1. The literature pages of one compound (refractiveindex.info `glass_family`),
   crystalline quartz apart from fused silica.
2. One maker's entries under exactly one glass name: a catalog that lists a
   name twice.
3. MIRROR_ENTRIES: entries of a third-party mirror, each linked by hand with
   the evidence. Anything not in it is a material of its own.

What this decides: a material is not an alternative to itself, and is listed
once. It shares no values: only literature pages answer for each other
(glassmatch.alternatives.Shared.pages), and a mirror entry neither gives nor
takes any.

Not linked, on purpose:

* INFRARED ZNS_BROAD, ZNS_IR, ZNS_VIS with each other, with CLEARTRAN or with
  the literature pages: zinc sulfide is sold in forms that differ (CVD, water
  clear, single crystal) and these entries do not say which they are.
* RPO "..._MOLD", ARCHER "...M" and LIGHTPATH "...M" with the glass they are
  moulded from: moulding changes the index, so it is another form.
* Two makers' glasses with one name (BAF8 is another glass at CDGM than at
  SCHOTT) or one set of coefficients (LIGHTPATH D-ZK3M, ARCHER L-BAL35M).
* INFRARED AMTIR3 with LIGHTPATH BD2, which have one set of coefficients: two
  makers' glasses, which LightPath calls equivalent.
* Grades with their own names: N-BK7 and N-BK7HT, H-K9L and H-K9L*.
"""
from __future__ import annotations

LITERATURE = "RII"                      # manufacturer_id of literature pages

_COMPOUND = "the entry's name is the compound's"
_COEFFICIENTS = "the maker's own glass name, and the same dispersion coefficients"

# mirror entry -> (material, evidence). The material is a key of
# material_keys: "RII:<compound>" or the glass_id of the entry it repeats.
MIRROR_ENTRIES = {
    "INFRARED-AGCL": ("RII:Silver chloride", _COMPOUND),
    "INFRARED-BAF2": ("RII:Barium fluoride", _COMPOUND),
    "INFRARED-CAF2": ("RII:Calcium fluoride (fluorite)", _COMPOUND),
    "INFRARED-CDTE": ("RII:Cadmium telluride", _COMPOUND),
    "INFRARED-CSBR": ("RII:Caesium bromide", _COMPOUND),
    "INFRARED-F_SILICA": ("RII:Fused silica", _COMPOUND),
    "INFRARED-GAAS": ("RII:Gallium arsenide", _COMPOUND),
    "INFRARED-GERMANIUM": ("RII:Germanium", _COMPOUND),
    "INFRARED-GE_LONG": ("RII:Germanium", "germanium fitted over 6-12 um"),
    "INFRARED-GE_OLD": ("RII:Germanium", "germanium, the same reference as GE_LONG"),
    "INFRARED-KBR": ("RII:Potassium bromide", _COMPOUND),
    "INFRARED-KCL": ("RII:Potassium chloride", _COMPOUND),
    "INFRARED-LIF": ("RII:Lithium fluoride", _COMPOUND),
    "INFRARED-MGF2": ("RII:Magnesium fluoride (magnesite)", _COMPOUND),
    "INFRARED-MGO": ("RII:Magnesium oxide (periclase)", _COMPOUND),
    "INFRARED-NACL": ("RII:Sodium chloride", _COMPOUND),
    "INFRARED-SAPPHIRE": ("RII:Aluminium oxide (sapphire)", _COMPOUND),
    "INFRARED-SILICON": ("RII:Silicon", _COMPOUND),
    "INFRARED-SPINEL": ("RII:Magnesium aluminate (spinel)", _COMPOUND),
    "INFRARED-SRF2": ("RII:Strontium fluoride", _COMPOUND),
    "INFRARED-ZNSE": ("RII:Zinc selenide", _COMPOUND),
    "ZEON-E48R": ("RII:Zeonex E48R", "the page measures the grade the mirror "
                                   "names; n_d agrees to 0.001"),
    "INFRARED-CLRTR_OLD": ("INFRARED-CLEARTRAN",
                           "Cleartran, from an older data sheet"),
    "INFRARED-AMTIR1": ("AMI-AMTIR-1", "the maker's own glass name; the index "
                                       "agrees within the tolerance AMI states"),
    "LIGHTPATH-BD2": ("LIGHTPATH-BD-2", "the maker's own glass name without its "
                                        "hyphen; the index agrees to 0.0002"),
    "LIGHTPATH-PBH71": ("OHARA-PBH71", _COEFFICIENTS),
    "RPO-VC78": ("SUMITA-VC78", _COEFFICIENTS),
    "RPO-D-LAK70": ("CDGM-D-LAK70", "the maker's own glass name, not moulded"),
    "LIGHTPATH-C0550": ("CORNING-C0550", _COEFFICIENTS),
    "CORNING-C05-50": ("CORNING-C0550", "C0550 with a hyphen, and the same "
                                        "dispersion coefficients"),
    "LIGHTPATH-D-ZLAF52LA_M": ("LIGHTPATH-D-ZLAF52LAM",
                               "one name; its comment is 'Ver. 2'"),
}


def _compound(glass_id: str, family: str) -> str:
    from glassmatch.material_properties import (FUSED_SILICA, QUARTZ,
                                                SILICA_FAMILY, SILICA_PAGES)
    if family != SILICA_FAMILY:
        return family
    # Films and a page that states no form stay with fused silica: only the
    # pages known to be crystals are another material.
    return QUARTZ if SILICA_PAGES.get(glass_id) == QUARTZ else FUSED_SILICA


def material_keys(db) -> dict:
    """glass_id -> material. Two entries with one key are one material."""
    g = db.glasses
    out, named = {}, {}
    for gid, maker, name, family in zip(
            *(g[c].astype(str) for c in ("glass_id", "manufacturer_id",
                                         "glass_name", "glass_family"))):
        if gid in MIRROR_ENTRIES:
            out[gid] = MIRROR_ENTRIES[gid][0]
        elif maker == LITERATURE:
            out[gid] = f"{LITERATURE}:{_compound(gid, family)}"
        else:
            out[gid] = named.setdefault((maker, name), gid)
    return out


def is_compound(key: str) -> bool:
    return key.startswith(f"{LITERATURE}:")
