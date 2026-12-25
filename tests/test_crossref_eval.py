"""How well Find Alternatives recovers stated equivalents
(glassmatch.crossref_eval), on small made-up tables."""
import pandas as pd
import pytest

from glassmatch import alternatives as alt
from glassmatch import crossref
from glassmatch import crossref_eval as cx
from glassmatch.database import GlassDatabase, load_default_database

# id -> (maker, n_d, V_d, density, status, source). The original is A-1.
GLASSES = {
    "A-1": ("A", 1.5000, 60.0, 2.5, "standard", "CAT"),
    "B-NEAR": ("B", 1.5010, 60.0, 2.5, "standard", "CAT"),
    "B-FAR": ("B", 1.5040, 60.0, 2.5, "standard", "CAT"),
    "C-NEXT": ("C", 1.5020, 60.0, 2.5, "standard", "CAT"),
    "C-HEAVY": ("C", 1.5001, 60.0, 9.0, "standard", "CAT"),
    "C-LAST": ("C", 1.5090, 60.0, 2.5, "standard", "CAT"),
    "B-OLD": ("B", 1.5000, 60.0, 2.5, "obsolete", "CAT"),
    "B-MIRROR": ("B", 1.5000, 60.0, 2.5, "standard", "MIRROR"),
    "B-NODATA": ("B", None, None, 2.5, "standard", "CAT"),
    "B-N": ("B", 1.5200, 61.5, 2.5, "standard", "CAT"),
    "B-V": ("B", 1.5050, 66.0, 2.5, "standard", "CAT"),
    "B-NV": ("B", 1.4800, 52.5, 2.5, "standard", "CAT"),
    "B-RAY": ("B", 1.5000, 60.0, 2.5, "standard", "CAT"),
}


def _db(skip=(), pairs=(), glasses=GLASSES):
    rows = {k: v for k, v in glasses.items() if k not in skip}
    props = [{"glass_id": g, "property": p, "value": x,
              "reference_wavelength_nm": 587.6, "data_type": "manufacturer",
              "source_id": src}
             for g, (_, n, v, d, _, src) in rows.items()
             for p, x in (("refractive_index_nd", n), ("abbe_number_vd", v),
                          ("density", d)) if x is not None]
    return GlassDatabase(
        manufacturers=pd.DataFrame([{"manufacturer_id": m, "name": m}
                                    for m in "ABC"]),
        glasses=pd.DataFrame([
            {"glass_id": g, "manufacturer_id": m, "glass_name": g,
             "glass_family": "x", "material_class": "oxide_glass",
             "status": st, "description": "",
             "optic_axis": "o" if g == "B-RAY" else ""}
            for g, (m, *_, st, _) in rows.items()]),
        properties=pd.DataFrame(props),
        sources=pd.DataFrame([
            {"source_id": "CAT", "license": "catalog"},
            {"source_id": "MIRROR", "license": "mirror-vintage-unknown; x"}]),
        equivalents=_pairs(*pairs))


def _pairs(*pairs):
    return pd.DataFrame([{"glass_id_a": a, "glass_id_b": b,
                          "relation": crossref.relation(crossref.SIMILAR, False),
                          "source_id": "S"}
                         for a, b in pairs],
                        columns=["glass_id_a", "glass_id_b", "relation",
                                 "source_id"])


def _one(partner, skip=(), **kw):
    """The row for A-1 -> partner."""
    rows = cx.evaluate(_db(skip, [("A-1", partner)]), **kw)
    hit = rows[rows["direction"] == cx.FORWARD]
    assert len(hit) == 1
    return hit.iloc[0]


# --- the metric -------------------------------------------------------------

def test_rank_overall_and_among_the_partners_maker():
    """C-NEXT (2nd) is behind B-NEAR, but first of maker C's glasses. By n,
    V and density (weights 3, 2, 1) C-HEAVY scores 82.8 and B-FAR 80."""
    near, nxt, far = (_one(p) for p in ("B-NEAR", "C-NEXT", "B-FAR"))
    assert (near["rank"], near["rank_in_maker"]) == (1, 1)
    assert (nxt["rank"], nxt["rank_in_maker"]) == (2, 1)
    assert (far["rank"], far["rank_in_maker"]) == (4, 2)
    assert near["listed"] and near["within_limits"] and near["cause"] == ""


def test_each_pair_is_searched_both_ways():
    rows = cx.evaluate(_db(pairs=[("A-1", "B-NEAR"), ("A-1", "C-NEXT")]))
    assert len(rows) == 4
    back = rows[rows["direction"] == cx.REVERSE]
    assert back["original"].tolist() == ["B-NEAR", "C-NEXT"]
    assert set(back["partner"]) == {"A-1"}
    assert set(back["partner_maker"]) == {"A"}
    assert back["listed"].all()


def test_an_obsolete_glass_still_works_as_the_original():
    rows = cx.evaluate(_db(pairs=[("A-1", "B-OLD")]))
    back = rows[rows["direction"] == cx.REVERSE].iloc[0]
    assert back["listed"] and back["rank"] == 1 and back["findable"]


def test_list_length_counts_all_rows_and_those_inside_the_limits():
    r = _one("B-NEAR")
    # Inside: B-NEAR, B-FAR, C-NEXT, C-HEAVY, C-LAST - five, so no top-up.
    assert (r["n_listed"], r["n_inside"]) == (5, 5)


# --- why a pair is missed ---------------------------------------------------

@pytest.mark.parametrize("partner, cause, findable", [
    ("B-GONE", "not in the database", False),
    ("B-OLD", "obsolete", False),
    ("B-MIRROR", "mirror-only", False),
    ("B-NODATA", "no index data", False),
    ("B-N", "outside the index limit", True),
    ("B-V", "outside the V limit", True),
    ("B-NV", "outside both limits", True),
    ("B-RAY", "dropped by something else", True),
])
def test_every_miss_has_a_cause(partner, cause, findable):
    r = _one(partner)
    assert not r["listed"] and pd.isna(r["rank"])
    assert r["cause"] == cause
    assert r["findable"] == findable


def test_an_original_without_index_or_not_in_the_database_is_no_data():
    rows = cx.evaluate(_db(pairs=[("B-NODATA", "B-NEAR"), ("B-GONE", "B-NEAR")]))
    ahead = rows[rows["direction"] == cx.FORWARD].set_index("original")
    assert ahead.loc["B-NODATA", "cause"] == "no index data"
    assert ahead.loc["B-GONE", "cause"] == "not in the database"
    assert not ahead["findable"].any()


def test_how_far_outside_is_in_multiples_of_the_limit():
    r = _one("B-N")
    assert r["d_n"] == pytest.approx(0.02) and r["d_v"] == pytest.approx(1.5)
    assert r["n_over"] == pytest.approx(2.0)
    assert r["v_over"] == pytest.approx(0.5)


def test_a_partner_listed_only_by_the_top_up_keeps_its_cause():
    """With under five inside, the nearest outside are listed below them."""
    r = _one("B-N", skip=("C-HEAVY", "C-LAST", "B-V", "B-FAR"))
    assert r["listed"] and not r["within_limits"]
    assert r["cause"] == "outside the index limit"


def test_a_pair_behind_only_variants_of_the_same_glass_is_told_apart():
    """H-K9L behind H-K9LGT is not the same failure as behind another glass:
    the rows say whether a glass of another code is ahead in that maker."""
    assert not _one("B-NEAR")["variants_only"]              # nothing is ahead
    assert not _one("B-FAR")["variants_only"]               # B-NEAR, 501600
    twin = {**GLASSES, "B-FAR2": ("B", 1.5041, 60.02, 2.52, "standard", "CAT")}
    db = _db(pairs=[("A-1", "B-FAR2")], skip=("B-NEAR",), glasses=twin)
    r = cx.evaluate(db).iloc[0]
    assert r["rank_in_maker"] == 2 and r["variants_only"]


# --- trying other limits and weights ----------------------------------------

def test_other_limits_reach_the_search():
    assert _one("B-N", limits={"n": 0.02})["within_limits"]


@pytest.mark.parametrize("limits, weights", [
    ({}, {}), ({"n": 0.005}, {}), ({"v": 7.0}, {}), ({}, {"density": 0.0}),
    ({"n": 0.02, "density": 9.0}, {"n": 1.0, "v": 7.0})])
def test_rescoring_a_wide_search_is_the_search_itself(monkeypatch, limits, weights):
    """Settings are compared by scoring one wide search again. That must give
    what find_alternatives gives with those limits and weights."""
    db = _db(skip=("B-RAY",))
    wide = alt.find_alternatives(db, "A-1", limits={"n": 0.03, "v": 10.0})
    got = cx.rescore(wide, limits, weights)
    for p, w in weights.items():
        monkeypatch.setitem(alt.PROPERTIES, p, (alt.PROPERTIES[p][0], w))
    want = alt.find_alternatives(db, "A-1", limits=limits)
    inside = want.table[want.table["within_limits"]].reset_index(drop=True)
    assert len(inside) >= 4
    cols = ["glass_id", "score", "within_limits", "n_compared"]
    pd.testing.assert_frame_equal(got.table[cols], inside[cols])
    assert got.limits == want.limits


def test_rescoring_covers_the_wider_limits_of_infrared_materials():
    db = load_default_database()
    want = alt.find_alternatives(db, "VITRON-IG5")
    inside = want.table[want.table["within_limits"]]["glass_id"].tolist()
    got = cx.rescore(cx.wide_search(db, "VITRON-IG5"), {}, {})
    assert want.triad is not None and got.table["glass_id"].tolist() == inside


def test_weights_can_change_which_glass_comes_first():
    """C-HEAVY is nearest in n and V, and far off in density."""
    wide = alt.find_alternatives(_db(), "A-1")
    assert wide.table["glass_id"].iloc[0] == "B-NEAR"
    first = cx.rescore(wide, {}, {"density": 0.0}).table["glass_id"].iloc[0]
    assert first == "C-HEAVY"


def test_every_setting_fits_inside_the_wide_search():
    for s in cx.SETTINGS.values():
        assert set(s) <= {"limits", "weights"}
        for p, x in s.get("limits", {}).items():
            assert x <= cx.WIDE[p]


def test_settings_are_compared_with_the_same_figures_as_the_search():
    db = _db(pairs=[("A-1", "B-NEAR"), ("A-1", "C-HEAVY"), ("A-1", "B-OLD")])
    t = cx.try_settings(db, db.equivalents, {
        "default": {}, "light": {"weights": {"density": 0.0}}})
    want = cx.evaluate(db)
    pd.testing.assert_frame_equal(t["default"][["listed", "rank"]],
                                  want[["listed", "rank"]])
    assert t["light"]["rank"].iloc[2] == 1


def test_chunks_give_the_same_rows_as_one_run():
    """The script spreads the pairs over processes, connected glasses
    together, so that each glass is searched once."""
    pairs = _pairs(("A-1", "B-NEAR"), ("C-LAST", "C-NEXT"), ("A-1", "B-FAR"))
    db = _db()
    whole = cx.evaluate(db, pairs)
    cut = cx.chunks(pairs, 2)
    assert sorted(len(c) for c in cut) == [1, 2]
    joined = pd.concat([cx.evaluate(db, c) for c in cut])
    pd.testing.assert_frame_equal(
        whole, joined.sort_values("pair", kind="stable").reset_index(drop=True))
    assert len(cx.chunks(pairs, 10)) == 2


def test_a_setting_is_summed_up_with_the_length_of_its_lists():
    """List lengths count each search once, however many partners it has, and
    pairs that cannot be found are left out of the figures only."""
    rows = cx.evaluate(_db(pairs=[("A-1", "B-NEAR"), ("A-1", "C-NEXT"),
                                  ("A-1", "B-OLD")]))
    r = cx.setting_row("default", rows)
    assert r["setting"] == "default" and r["pairs"] == 5
    assert r["top1_in_maker"] == cx.figures(
        rows[rows["findable"]], "rank_in_maker")["top1"]
    lengths = rows.drop_duplicates("original")["n_inside"]
    assert len(lengths) == 4
    assert r["list_mean"] == pytest.approx(lengths.mean(), abs=0.05)


def test_the_candidate_setting_is_chosen_by_rule():
    """Most partners first among their maker's glasses, then in the top 3,
    then the shorter lists; the default (first) keeps its place in a tie."""
    t = pd.DataFrame({"setting": ["default", "same", "longer", "worse"],
                      "top1_in_maker": [8, 8, 8, 7],
                      "top3_in_maker": [9, 9, 9, 10],
                      "list_mean": [5.0, 5.0, 6.0, 1.0]})
    assert cx.best_setting(t) == "default"
    t.loc[2, "top1_in_maker"] = 9
    assert cx.best_setting(t) == "longer"


# --- figures ----------------------------------------------------------------

def _rows(ranks, findable=True):
    return pd.DataFrame({
        "listed": [r is not None for r in ranks],
        "within_limits": [r is not None for r in ranks],
        "rank": [float("nan") if r is None else r for r in ranks],
        "rank_in_maker": [float("nan") if r is None else 1 for r in ranks],
        "findable": findable})


def test_figures_use_every_pair_as_the_denominator():
    f = cx.figures(_rows([1, 2, 4, 11, None]))
    assert (f["pairs"], f["listed"]) == (5, 4)
    assert [f[f"top{k}"] for k in (1, 3, 5, 10)] == [1, 2, 3, 3]
    # A miss is behind every pair that was listed: median of 1 2 4 11 inf.
    assert f["median_rank"] == 4


def test_the_median_rank_is_infinite_when_half_are_missed():
    assert cx.figures(_rows([1, None, None]))["median_rank"] == float("inf")
    assert cx.figures(_rows([]))["pairs"] == 0


def test_figures_among_one_makers_glasses():
    assert cx.figures(_rows([7, 9, None]), "rank_in_maker")["top1"] == 2


def test_one_miss_is_never_rounded_to_all():
    assert cx._share(360, 361) == "360 (99.7%)"


# --- the split --------------------------------------------------------------

def test_split_is_fixed_and_about_70_30():
    ids = [f"HIKARI-{i}" for i in range(4000)]
    parts = [cx.part(i) for i in ids]
    assert parts == [cx.part(i) for i in ids]
    assert set(parts) == {cx.TUNING, cx.HELD_BACK}
    assert parts.count(cx.TUNING) / len(ids) == pytest.approx(0.7, abs=0.03)
    # Pinned: a changed hash would move glasses between the parts.
    assert [cx.part(g) for g in ("HIKARI-J-BAF10", "HIKARI-J-BK7A",
                                 "SCHOTT-N-BK7")] == [
        cx.HELD_BACK, cx.HELD_BACK, cx.TUNING]


def test_both_directions_and_all_partners_of_a_glass_are_in_one_part():
    rows = cx.evaluate(_db(pairs=[("A-1", "B-NEAR"), ("A-1", "C-NEXT")]))
    assert set(rows["part"]) == {cx.part("A-1")}


def _stated(*rows):
    return pd.DataFrame(rows, columns=["glass_id_a", "glass_id_b", "source_id"])


def _ids(part, n, prefix):
    """n ids whose own hash puts them in `part`."""
    return [g for g in (f"{prefix}-{i}" for i in range(200)) if cx.part(g) == part][:n]


def test_connected_glasses_are_never_in_both_parts():
    """The same two glasses stated by two makers, the other way round, or
    through a third glass, must share a part - or a held-back pair would have
    been tuned on."""
    h1, h2 = _ids(cx.HELD_BACK, 1, "HIKARI")[0], _ids(cx.TUNING, 1, "OHARA")[0]
    parts = cx.parts(_stated((h1, h2, "S1"), (h2, h1, "S2"), (h2, "X-1", "S2"),
                             ("X-2", "X-1", "S3")))
    assert parts.nunique() == 1


def test_a_group_with_a_glass_tuned_on_before_stays_in_the_tuning_part():
    old = next(iter(cx.FIRST_SOURCES))
    tuned = _ids(cx.TUNING, 1, "HIKARI")[0]
    back = _ids(cx.HELD_BACK, 2, "HIKARI")
    parts = cx.parts(_stated((back[0], "A-0", "NEW"), (tuned, "A-0", old),
                             (back[1], "A-9", old)))
    assert parts.tolist() == [cx.TUNING, cx.TUNING, cx.HELD_BACK]


def test_the_shipped_pairs_split_without_overlap():
    eq = load_default_database().equivalents
    parts = cx.parts(eq)
    a, b = ({*eq["glass_id_a"][parts == p], *eq["glass_id_b"][parts == p]}
            for p in (cx.TUNING, cx.HELD_BACK))
    assert not a & b
    assert 0.15 < (parts == cx.HELD_BACK).mean() < 0.4


# --- the report -------------------------------------------------------------

def test_a_pair_stated_twice_counts_once_in_the_total_and_for_each_maker():
    db = _db(pairs=[("A-1", "B-NEAR"), ("B-NEAR", "A-1")])
    db.equivalents["source_id"] = ["S1", "S2"]
    rows = cx.evaluate(db)
    assert len(rows) == 4 and len(cx.distinct(rows)) == 2
    text = cx.markdown(rows)
    assert "1 different pair" in text
    assert text.count("(S1), as stated") and text.count("(S2), as stated")


def test_limit_comparison_gives_lost_pairs_and_list_length():
    db = _db(pairs=[("A-1", "B-NEAR"), ("A-1", "B-FAR")])
    found = cx.try_settings(db, db.equivalents, {
        "default": {}, "index limit 0.002": {"limits": {"n": 0.002}}})
    t = cx.compare(found, "default", "index limit 0.002")
    assert t["lost"].sum() == 2                 # B-FAR, both ways
    assert (t["list_after"] < t["list_before"]).all()


# --- the real pairs ---------------------------------------------------------

def test_report_covers_every_stated_pair_and_explains_every_miss():
    """A few real pairs, through the same code as the script."""
    db = load_default_database()
    pairs = db.equivalents.iloc[::100]
    rows = cx.evaluate(db, pairs)
    assert len(rows) == 2 * len(pairs)
    assert (rows["cause"] != "")[~rows["listed"]].all()
    text = cx.markdown(rows)
    assert f"{len(pairs)} statements" in text
    assert cx.TUNING in text and cx.HELD_BACK in text
