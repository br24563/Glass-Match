"""Measure how well Find Alternatives recovers the equivalents makers state.

    python scripts/evaluate_cross_references.py              # the figures
    python scripts/evaluate_cross_references.py --settings   # and other limits, weights

Needs only the repository: no network, no staged files. Searches both glasses
of every pair in data/normalized/equivalents.csv (glassmatch.crossref_eval)
and writes:

* docs/validation/crossref_eval.csv - one row per pair and direction: listed,
  ranks, distance in n and V, and why it is not inside the limits.
* docs/VALIDATION.md - the summary, regenerated between its markers.
* with --settings, docs/validation/crossref_settings.csv - the same figures
  with other limits and weights, and their block in docs/VALIDATION.md. All
  settings are compared on the tuning part; only the default and the best of
  them are then reported on the held-back part.

Run it again, with --settings, after a change to the pairs, the properties, or
the limits and weights in glassmatch/alternatives.py.
"""
from __future__ import annotations

import argparse
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from glassmatch import crossref_eval as cx  # noqa: E402
from glassmatch.database import load_default_database  # noqa: E402

ROWS = ROOT / "docs" / "validation" / "crossref_eval.csv"
TRIED = ROOT / "docs" / "validation" / "crossref_settings.csv"
SUMMARY = ROOT / "docs" / "VALIDATION.md"
CHUNKS = 18                         # more than processes: lists differ in length
# Left open when only one maker's pairs were there, so looked at on its own.
ASKED = "V limit 2"
_db = None


def _work(pairs: pd.DataFrame, settings: dict) -> dict:
    """{name: rows}: None is the search itself; each setting is found by
    scoring one wide search again."""
    global _db
    if _db is None:                     # once per process
        _db = load_default_database()
    return {None: cx.evaluate(_db, pairs),
            **(cx.try_settings(_db, pairs, settings) if settings else {})}


def _run(pairs: pd.DataFrame, settings: dict, jobs: int) -> dict:
    """_work over all pairs, spread over the processes."""
    parts = cx.chunks(pairs, CHUNKS)
    with ProcessPoolExecutor(jobs) as pool:
        done = list(pool.map(_work, parts, [settings] * len(parts)))
    return {name: pd.concat([d[name] for d in done]).sort_values(
                "pair", kind="stable").reset_index(drop=True)
            for name in done[0]}


def _check(real: pd.DataFrame, rescored: pd.DataFrame) -> None:
    """The default setting, scored again, must rank as the search does."""
    inside = real["within_limits"]
    if not (real["rank"].where(inside).equals(rescored["rank"])
            and real["n_inside"].equals(rescored["n_inside"])):
        raise SystemExit("scoring again does not reproduce the search: "
                         "crossref_eval.rescore is out of date")


def _replace_block(name: str, block: str) -> None:
    """Put `block` between the <!-- name:begin/end --> markers."""
    begin, end = f"<!-- {name}:begin -->", f"<!-- {name}:end -->"
    text = SUMMARY.read_text(encoding="utf-8")
    if begin not in text or end not in text:
        raise SystemExit(f"{SUMMARY.name} has no {begin} ... {end}")
    text = (text[:text.index(begin)] + f"{begin}\n\n{block}\n{end}"
            + text[text.index(end) + len(end):])
    SUMMARY.write_text(text, encoding="utf-8", newline="\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--settings", action="store_true",
                    help="also try other limits and weights")
    ap.add_argument("--jobs", type=int, help="processes (default: half the CPUs, at most 6)",
                    default=max(1, min(6, (os.cpu_count() or 2) // 2)))
    args = ap.parse_args(argv)
    pairs = load_default_database().equivalents
    pairs = pairs.assign(part=cx.parts(pairs))      # before they are cut up
    found = _run(pairs, cx.SETTINGS if args.settings else {}, args.jobs)
    rows = found.pop(None)
    ROWS.parent.mkdir(parents=True, exist_ok=True)
    rows.to_csv(ROWS, index=False, float_format="%.4g", lineterminator="\n")
    block = cx.markdown(rows)
    _replace_block("crossref", block)
    print(block)
    if args.settings:
        _check(rows, found["default"])

        def table(part, names):
            return pd.DataFrame([cx.setting_row(n, r[r["part"] == part])
                                 for n in names for r in (found[n],)])
        tuning = table(cx.TUNING, found)
        best = cx.best_setting(tuning)
        held = table(cx.HELD_BACK, dict.fromkeys(("default", best)))
        pd.concat([tuning.assign(part=cx.TUNING), held.assign(part=cx.HELD_BACK)]
                  ).to_csv(TRIED, index=False, lineterminator="\n")
        block = (f"**Tuning part**\n\n{cx.settings_markdown(tuning)}\n"
                 f"Best on the tuning part: {best}.\n\n**Held-back part**\n\n"
                 + cx.settings_markdown(held)
                 + f"\n**{ASKED} against the default**\n\n"
                 + cx.compare_markdown(cx.compare(found, "default", ASKED)))
        _replace_block("crossref-settings", block)
        print(block)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
