"""Makers' cross-reference tables (glassmatch.importers.crossref_tables) and
how a stated pair is worded (glassmatch.crossref). Made-up tables only."""
import pandas as pd
import pytest

from glassmatch import crossref
from glassmatch.alternatives import find_alternatives
from glassmatch.cli import main as cli
from glassmatch.database import load_default_database
from glassmatch.equivalency import curated_equivalents
from glassmatch.importers import crossref_tables as ct


def _plain(rows):
    return [(r.own, r.maker, r.name, r.bracketed) for r in rows]


# --- OHARA's web page -------------------------------------------------------

HTML = """<p>text</p><table><tr><td colspan="2">OHARA</td><td colspan="2">SCHOTT</td>
<td colspan="2">HOYA</td></tr>
<tr><td>CODE</td><td>G.T.</td><td>CODE</td><td>G.T.</td><td>CODE</td><td>G.T.</td></tr>
<tr><td>500600</td><td><a href="x.pdf">S-AA 4</a></td><td>500601</td><td>N-AA1</td>
<td>500602<br />501602</td><td>AAC1<br>(AAC2)</td></tr>
<tr><td>600500</td><td>S-BB1</td><td>&#8211;</td><td>&#8211;</td>
<td>610500</td><td>\uff08BBC1\uff09</td></tr></table>"""


def test_web_table_gives_one_row_per_named_glass():
    assert _plain(ct.html_rows(HTML)) == [
        ("S-AA4", "SCHOTT", "N-AA1", False),
        ("S-AA4", "HOYA", "AAC1", False),
        ("S-AA4", "HOYA", "AAC2", True),
        ("S-BB1", "HOYA", "BBC1", True)]


def test_a_web_table_with_other_columns_is_refused():
    with pytest.raises(ValueError, match="column"):
        ct.html_rows(HTML.replace("G.T.", "Price"))
    with pytest.raises(ValueError, match="no table"):
        ct.html_rows("<p>moved</p>")


# --- OHARA's PDF sheet ------------------------------------------------------

def test_pdf_sheet_lines():
    rows = ct.sheet_rows(["Ohara", "500600 S-AA1 - -", "500610 S- AA2V N-AA2 500611",
                          "2001291 S-CC1  N-CC1 001291", "see page 500600",
                          "500620 S-DD1 N-DD1HT ultra 500620"])
    assert _plain(rows) == [("S-AA2V", "SCHOTT", "N-AA2", False),
                            ("S-CC1", "SCHOTT", "N-CC1", False),
                            ("S-DD1", "SCHOTT", "N-DD1HTultra", False)]


def test_two_names_in_one_pdf_cell_are_read_only_when_known():
    rows = ct.sheet_rows(["904313 S-LAH95 N-LASF46A/46B 904313"])
    assert [r.name for r in rows] == ["N-LASF46A", "N-LASF46B"]
    with pytest.raises(ValueError, match="N-XX1/YY"):
        ct.sheet_rows(["500600 S-AA1 N-XX1/YY 500600"])


# --- CDGM's PDF index -------------------------------------------------------

X = (60, 130, 195, 260, 326, 382, 439, 500)         # a point in each column


def _chars(*lines):
    """Characters as pypdf reports them: the first of a cell may have no
    position (0, 0)."""
    out = []
    for k, line in enumerate(lines):
        for x, cell in zip(X, line):
            for i, ch in enumerate(cell):
                lost = i == 0 and k > 0 and x > 100
                out.append((0, 0, ch) if lost else (x + 4 * i, 700 - 20 * k, ch))
    return out


HEAD = ("Code", "Type") * 4


def test_index_cells_are_told_apart_by_position():
    rows = ct.index_rows(_chars(
        HEAD, ("500600", "H-A1", "500-601", "AC1", "", "", "500602", "N-A1"),
        ("600500", "H-B1*", "", "", "(610500)", "(S-B1)", "", ""),
        ("700400", "H-C1", "", "", "", "", "", "")))
    assert _plain(rows) == [("H-A1", "HOYA", "AC1", False),
                            ("H-A1", "SCHOTT", "N-A1", False),
                            ("H-B1*", "OHARA", "S-B1", True)]
    assert [r.code for r in rows] == ["500601", "500602", "610500"]


def test_an_index_page_laid_out_otherwise_is_refused():
    with pytest.raises(ValueError, match="column"):
        ct.index_rows(_chars(("Type", "Code") * 4))


# --- matching names to glasses ----------------------------------------------

def test_names_are_matched_exactly_or_counted_by_cause():
    rows = [ct.Row("S-AA1", "SCHOTT", "N-AA1", False, ""),
            ct.Row("S-AA1", "SCHOTT", "N-AA1H", False, ""),
            ct.Row("S-GONE", "SCHOTT", "N-AA1", False, ""),
            ct.Row("S-GONE", "HOYA", "AC1", True, ""),
            ct.Row("s-aa1", "SCHOTT", "n-aa1", False, "")]
    found, missed = ct.resolve(rows, "OHARA", {"OHARA-S-AA1", "SCHOTT-N-AA1"})
    # The last row repeats the first: one pair.
    assert [(a, b) for a, b, _ in found] == [("OHARA-S-AA1", "SCHOTT-N-AA1")]
    assert [why for _, why in missed] == [ct.NO_OTHER, ct.NO_OWN, ct.NO_BOTH]


# --- what the maker states --------------------------------------------------

def test_the_relation_keeps_codes_and_brackets_apart():
    wording = {crossref.relation(k, b) for k in crossref.KINDS for b in (False, True)}
    assert len(wording) == 2 * len(crossref.KINDS)
    for k in crossref.KINDS:
        assert crossref.kind(crossref.relation(k, True)) == k
        assert crossref.bracketed(crossref.relation(k, True))
        assert not crossref.bracketed(crossref.relation(k, False))
        assert "meaning not stated" in crossref.relation(k, True)
    # The wording of the pairs already stored.
    assert crossref.kind("similar glass (manufacturer cross-reference)") == crossref.SIMILAR
    assert crossref.kind("near-equivalent") == crossref.REVIEWED


def test_a_code_match_is_never_worded_as_a_stated_equivalent():
    text = crossref.describe(crossref.relation(crossref.CODE, False), "CDGM-X")
    assert "code" in text and "CDGM-X" in text
    assert "similar glass " not in text and "equivalent" not in text
    assert "similar glass" in crossref.describe(
        crossref.relation(crossref.SIMILAR, False), "OHARA-X")
    assert "brackets" in crossref.describe(
        crossref.relation(crossref.CODE, True), "CDGM-X")


def test_a_pair_stated_by_two_makers_names_both():
    eq = pd.DataFrame([("A", "B", crossref.relation(crossref.SIMILAR, False), "S1"),
                       ("B", "A", crossref.relation(crossref.CODE, False), "S2"),
                       ("A", "C", crossref.relation(crossref.CODE, False), "S2")],
                      columns=["glass_id_a", "glass_id_b", "relation", "source_id"])
    said = crossref.partners(eq, "A")
    assert set(said) == {"B", "C"}
    assert "S1" in said["B"] and "S2" in said["B"]
    # The stronger statement leads.
    assert said["B"].index("S1") < said["B"].index("S2")
    assert crossref.partners(eq, "Z") == {}


# --- where users see it -----------------------------------------------------

@pytest.fixture(scope="module")
def db():
    return load_default_database()


def test_alternatives_say_what_each_maker_states(db):
    t = find_alternatives(db, "CDGM-H-ZF52").table.set_index("glass_id")
    said = t.at["SCHOTT-N-SF57", "cross_reference"]
    assert "glass code match only (CDGM" in said
    assert "similar glass (HIKARI" in find_alternatives(
        db, "HIKARI-J-BAF10").table.set_index("glass_id").at[
        "SCHOTT-N-BAF10", "cross_reference"]


def test_command_line_does_not_call_a_code_match_a_similar_glass(db, capsys):
    assert cli(["alternatives", "CDGM-H-TF5", "--top", "8"]) == 0
    line = next(x for x in capsys.readouterr().out.splitlines()
                if "SCHOTT-N-KZFS5 " in x)
    assert "glass code match only (CDGM-PDF-2026-09)" in line
    assert "similar" not in line


def test_glass_page_table_says_what_is_stated():
    eq = pd.DataFrame({
        "glass_id_a": ["A", "C"], "glass_id_b": ["B", "A"],
        "relation": [crossref.relation(crossref.CODE, False),
                     crossref.relation(crossref.SIMILAR, False)],
        "source_id": ["S1", "S2"], "notes": ""})
    cur = curated_equivalents(eq, "A").set_index("source_id")
    assert cur.at["S1", "verification"] == "curated - glass code match only (S1)"
    assert cur.at["S2", "verification"] == "curated - similar glass (S2)"


def test_a_pair_two_makers_state_counts_once():
    eq = pd.DataFrame({"glass_id_a": ["A", "B", "A"], "glass_id_b": ["B", "A", "C"],
                       "relation": "", "source_id": ["S1", "S2", "S1"]})
    assert crossref.distinct_pairs(eq) == 2
    assert crossref.distinct_pairs(eq.iloc[:0]) == 0


def test_shipped_pairs_keep_what_the_makers_state(db):
    eq = db.equivalents
    ids = set(db.glasses["glass_id"])
    assert set(eq["glass_id_a"]) <= ids and set(eq["glass_id_b"]) <= ids
    assert set(eq["source_id"]) <= set(db.sources["source_id"])
    assert not eq.duplicated(["glass_id_a", "glass_id_b", "source_id"]).any()
    # Only CDGM's index rests on glass codes, and none of it is worded otherwise.
    code = eq["relation"].map(crossref.kind) == crossref.CODE
    assert (code == eq["source_id"].str.startswith("CDGM-PDF")).all() and code.sum() > 400
    # HOYA's terms do not allow its index to be reproduced.
    assert not eq["source_id"].str.contains("HOYA-X").any()
    one = eq[(eq["glass_id_a"] == "CDGM-H-FK95N") & (eq["glass_id_b"] == "HOYA-FCD100")]
    assert crossref.bracketed(one["relation"].iloc[0])
