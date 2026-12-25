"""Edited data files must show in a running app, without a restart.

Streamlit leaves arguments whose name starts with an underscore out of a
cache key, so a fingerprint of the data passed as `_key` was never compared.
"""
import ast
import shutil
from pathlib import Path

import pytest

from glassmatch import database
from glassmatch.database import DEFAULT_DATA_DIR, GlassDatabase

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = Path(__file__).resolve().parents[1] / "app.py"


@pytest.fixture
def data(tmp_path, monkeypatch):
    """A copy of the data that the app reads, to edit while it runs."""
    folder = tmp_path / "data"
    shutil.copytree(DEFAULT_DATA_DIR, folder)
    monkeypatch.setattr(database, "DEFAULT_DATA_DIR", folder)
    monkeypatch.setattr(database, "load_default_database",
                        lambda: GlassDatabase.load(folder))
    monkeypatch.chdir(APP.parent)
    return folder


def _retire_n_bk7(folder):
    path = folder / "glasses.csv"
    rows = path.read_text(encoding="utf-8").split("\n")
    [i] = [i for i, r in enumerate(rows) if r.startswith("SCHOTT-N-BK7,")]
    assert rows[i].count(",preferred,") == 1
    rows[i] = rows[i].replace(",preferred,", ",obsolete,")
    path.write_text("\n".join(rows), encoding="utf-8", newline="\n")


def _alternatives_to_bk7(app):
    assert not app.exception, [str(e.value) for e in app.exception]
    [first, *_] = [d.value for d in app.dataframe if "closeness" in d.value.columns]
    return set(first["glass"])


def test_edited_data_shows_without_a_restart(data):
    app = AppTest.from_file(str(APP), default_timeout=600).run()
    app.selectbox(key="alt_glass").set_value("SCHOTT-BK7").run()
    assert "N-BK7" in _alternatives_to_bk7(app)
    _retire_n_bk7(data)
    assert "N-BK7" not in _alternatives_to_bk7(app.run())


def test_data_edited_during_a_run_is_not_kept_as_old_results(data, monkeypatch):
    """The files change after the database is read but before the page is done:
    what that run computes belongs to the old data, not to the new."""
    load, edits = database.load_default_database, [_retire_n_bk7]

    def load_then_edit():
        db = load()
        if edits:
            edits.pop()(data)
        return db

    app = AppTest.from_file(str(APP), default_timeout=600)
    app.session_state["alt_glass"] = "SCHOTT-BK7"
    monkeypatch.setattr(database, "load_default_database", load_then_edit)
    assert "N-BK7" in _alternatives_to_bk7(app.run())
    assert "N-BK7" not in _alternatives_to_bk7(app.run())


def test_no_cached_function_hides_an_argument_from_its_key():
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    cached = [f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef)
              and any("cache_" in ast.unparse(d) for d in f.decorator_list)]
    assert len(cached) >= 10
    assert not [(f.name, a.arg) for f in cached
                for a in f.args.args + f.args.kwonlyargs if a.arg.startswith("_")]
