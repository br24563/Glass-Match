"""Read the cross-reference tables makers publish: OHARA's web page and PDF
sheet, and the index in CDGM's data book.

Each reader returns Rows: the maker's own glass, the other maker and its
glass, whether that name is in brackets, and the glass code printed for it.
Names are matched to the database exactly (`resolve`); a name that is not
there is counted, never matched to something that looks like it. A table laid
out differently from the one the reader was written for is an error.
"""
from __future__ import annotations

import html
import re
from typing import NamedTuple

MAKERS = ("SCHOTT", "HOYA", "OHARA", "HIKARI", "SUMITA", "CDGM")
_BLANK = {"", "-", "\u2013", "\u2014"}

NO_OWN = "the maker's own glass is not in the database"
NO_OTHER = "the named glass is not in the database"
NO_BOTH = "neither glass is in the database"


class Row(NamedTuple):
    own: str
    maker: str
    name: str
    bracketed: bool
    code: str           # six digits, "" where it cannot be told which is meant


def _name(text: str) -> tuple:
    """(name without spaces and brackets, whether it was in brackets)."""
    s = re.sub(r"\s+", "", text)
    m = re.fullmatch(r"[(\uff08](.+)[)\uff09]", s)
    return (m[1], True) if m else (s, False)


def _codes(text: str) -> list:
    return re.findall(r"\d{6}", re.sub(r"(\d{3})-(\d{3})", r"\1\2", text))


# --- OHARA's web page -------------------------------------------------------

def html_rows(page: str) -> list:
    """Tables with a row of makers, then CODE / G.T. for each. A cell may hold
    several glasses, one per line."""
    out = []
    tables = re.findall(r"<table.*?</table>", page, re.S | re.I)
    if not tables:
        raise ValueError("no table on the page")
    for table in tables:
        grid = [[_cell_lines(c) for c in re.findall(
            r"<t[hd]\b.*?</t[hd]>", r, re.S | re.I)]
            for r in re.findall(r"<tr\b.*?</tr>", table, re.S | re.I)]
        makers = [" ".join(c).upper() for c in grid[0]]
        heads = [" ".join(c) for c in grid[1]] if len(grid) > 1 else []
        if (makers[:1] != ["OHARA"] or not set(makers) <= set(MAKERS)
                or heads != ["CODE", "G.T."] * len(makers)):
            raise ValueError(f"unexpected column heads: {makers} / {heads}")
        for cells in grid[2:]:
            if len(cells) != len(heads):
                raise ValueError(f"unexpected number of columns: {cells}")
            own = _name("".join(cells[1]))[0]
            for k, maker in enumerate(makers[1:], 1):
                names = [n for n in cells[2 * k + 1] if n not in _BLANK]
                codes = _codes(" ".join(cells[2 * k]))
                for i, n in enumerate(names):
                    code = (codes[0] if len(codes) == 1 else
                            codes[i] if len(codes) == len(names) else "")
                    out.append(Row(own, maker, *_name(n), code))
    return out


def _cell_lines(cell: str) -> list:
    text = re.sub(r"<[^>]+>", "", re.sub(r"<br\b[^>]*>", "\n", cell, flags=re.I))
    lines = [re.sub(r"\s+", " ", x).strip() for x in html.unescape(text).split("\n")]
    return [x for x in lines if x]


# --- OHARA Corporation's PDF sheet ------------------------------------------

# Cells that name two glasses, written out. Another "/" is an error: how a
# name continues after it cannot be told by rule.
TWO_NAMES = {"N-KZFS4/HT": ("N-KZFS4", "N-KZFS4HT"), "F2/F2HT": ("F2", "F2HT"),
             "N-LAK33A/B": ("N-LAK33A", "N-LAK33B"),
             "N-LASF46A/46B": ("N-LASF46A", "N-LASF46B")}


def sheet_rows(lines) -> list:
    """Text lines 'code, OHARA glass, SCHOTT glass, code'; '- -' for none."""
    out = []
    for line in lines:
        m = re.fullmatch(r"\d{6,7} (.+?) (\S+(?: ultra)?) (\d{6})",
                         re.sub(r"\s+", " ", line).strip())
        if not m:
            continue
        cell = _name(m[2])[0]
        if "/" in cell and cell not in TWO_NAMES:
            raise ValueError(f"two names in one cell, not known: {cell}")
        out += [Row(_name(m[1])[0], "SCHOTT", n, False, m[3])
                for n in TWO_NAMES.get(cell, (cell,))]
    return out


# --- CDGM's index -----------------------------------------------------------

INDEX_MAKERS = ("CDGM", "HOYA", "OHARA", "SCHOTT")
# The ruled lines of the table, in points from the left of the page.
INDEX_EDGES = (51, 101, 174, 224, 304, 355, 418, 468, 542)


def index_rows(chars) -> list:
    """One page, from its characters (x, y, text) in the order they are drawn.
    A blank cell can only be told by position. pypdf reports some characters
    at (0, 0); they belong with the one that follows."""
    placed, last = [], None
    for x, y, text in reversed(list(chars)):
        if (x, y) != (0, 0):
            last = (x, y)
        if last and text.strip():
            placed.append((*last, text.strip()))
    lines = {}
    for x, y, text in reversed(placed):
        col = next((i for i in range(8)
                    if INDEX_EDGES[i] <= x < INDEX_EDGES[i + 1]), None)
        if col is None:
            continue
        key = next((k for k in lines if abs(k - y) < 4), y)
        cells = lines.setdefault(key, [""] * 8)
        cells[col] += text
    grid = [lines[k] for k in sorted(lines, reverse=True)]
    head = next((i for i, c in enumerate(grid) if c == ["Code", "Type"] * 4), None)
    if head is None:
        raise ValueError("no Code / Type column heads where they were expected")
    out = []
    for cells in grid[head + 1:]:
        own = cells[1]
        if not own:                     # the page number
            continue
        for k, maker in enumerate(INDEX_MAKERS[1:], 1):
            if cells[2 * k + 1]:
                name, brackets = _name(cells[2 * k + 1])
                out.append(Row(own, maker, name, brackets,
                               "".join(_codes(cells[2 * k]))))
    return out


# --- matching ---------------------------------------------------------------

def resolve(rows, own_maker: str, ids) -> tuple:
    """([(own id, other id, Row)], [(Row, cause)]). Ids are built as the
    catalogs' importers build them; a repeated pair is given once."""
    def gid(maker, name):
        return f"{maker}-{name}".upper()
    found, missed, seen = [], [], set()
    for r in rows:
        a, b = gid(own_maker, r.own), gid(r.maker, r.name)
        if a in ids and b in ids:
            if (a, b) not in seen:
                seen.add((a, b))
                found.append((a, b, r))
        else:
            missed.append((r, NO_BOTH if a not in ids and b not in ids
                           else NO_OWN if a not in ids else NO_OTHER))
    return found, missed
