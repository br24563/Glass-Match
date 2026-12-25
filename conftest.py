"""Make the repository root importable however pytest is invoked.

The `pytest` console script does not put the current working directory on
``sys.path`` (unlike ``python -m pytest``). On Linux CI that made every
``import glassmatch`` fail at collection: 12 collection errors and exit code 2
in about a second, while the same command passed on Windows. Relying on the
invocation directory is a portability trap, so the root is added explicitly here.
"""
import sys
from pathlib import Path

ROOT = str(Path(__file__).resolve().parent)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# Tests never read or write the user's derived-data cache (glassmatch.cache):
# a run gets its own empty one, so results cannot depend on earlier sessions.
import os  # noqa: E402
import tempfile  # noqa: E402

import pytest  # noqa: E402

if "GLASSMATCH_CACHE_DIR" not in os.environ:
    os.environ["GLASSMATCH_CACHE_DIR"] = tempfile.mkdtemp(prefix="glassmatch-cache-")


@pytest.fixture
def db_without_csi_density():
    """The database with caesium iodide's density taken away: near N-SF6 it is
    the one lighter candidate, so a "lighter" search there finds only a
    material whose density is unknown. A copy of its own, kept off disk."""
    from glassmatch.database import GlassDatabase
    db = GlassDatabase.load(use_cache=False)
    csi = (db.properties["glass_id"].str.startswith("RII-CSI")
           & (db.properties["property"] == "density"))
    assert csi.any()
    db.properties = db.properties[~csi].reset_index(drop=True)
    for cached in ("_prop_idx", "_prop_cols"):
        db.__dict__.pop(cached, None)
    return db
