"""Local derived-data cache: Parquet copies of the database and its summaries.

The CSVs in data/normalized stay the source of truth (reviewable, diffable,
pinned by MANIFEST.json). Parsing ~30 MB of CSV and recomputing the summary,
line indices and validation report cost most of a cold start, so the first
load writes them as Parquet / JSON to a per-user cache directory and later
loads read those instead.

The cache key covers everything that could change the answer: the package
version, the manifest's data version, every CSV's name, size and mtime, and a
content hash of the code that computes the tables. A changed file, a code
fix, a new release or a rebuilt manifest is a new key - a stale cache is
never read. Any cache failure (read-only disk, missing pyarrow) falls
back to the CSV path silently: the cache can make GlassMatch faster, never
different.

Location: GLASSMATCH_CACHE_DIR, else %LOCALAPPDATA%\\glassmatch\\cache on
Windows, else $XDG_CACHE_HOME/glassmatch or ~/.cache/glassmatch. Set
GLASSMATCH_CACHE=0 to disable.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
from pathlib import Path

import pandas as pd


def enabled() -> bool:
    return os.environ.get("GLASSMATCH_CACHE", "1") != "0"


def root() -> Path:
    env = os.environ.get("GLASSMATCH_CACHE_DIR")
    if env:
        return Path(env)
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "glassmatch" / "cache"
    base = os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache")
    return Path(base) / "glassmatch"


def key(data_dir) -> str:
    """Hash of package version, data version, every CSV's size + mtime, and
    the code that computes the cached tables (see code_fingerprint)."""
    from glassmatch import __version__
    from glassmatch.manifest import read_manifest
    d = Path(data_dir)
    parts = [__version__, str((read_manifest(d) or {}).get("data_version")),
             code_fingerprint()]
    for p in sorted(d.glob("*.csv")):
        st = p.stat()
        parts.append(f"{p.name}:{st.st_size}:{st.st_mtime_ns}")
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:16]


_CODE_FP = None


def code_fingerprint() -> str:
    """Content hash of the Python that builds cached tables: the glassmatch
    package, and app.py + glassmatch_app beside it in a checkout. A fix to a
    calculation is a new key, so a cached result computed by the old code is
    never read (the package version alone does not change between
    releases). Content, not mtime: line-ending or sync touches don't count."""
    global _CODE_FP
    if _CODE_FP is None:
        pkg = Path(__file__).resolve().parent
        files = sorted(pkg.rglob("*.py"))
        root = pkg.parent
        if (root / "app.py").exists():
            files += [root / "app.py"] + sorted((root / "glassmatch_app").rglob("*.py"))
        h = hashlib.sha1()
        for f in files:
            try:
                h.update(f.read_bytes().replace(b"\r\n", b"\n"))
            except OSError:
                pass
        _CODE_FP = h.hexdigest()[:16]
    return _CODE_FP


def directory(data_dir) -> Path | None:
    """This data's cache directory (created), or None when caching is off or
    the location is not writable."""
    if not enabled():
        return None
    try:
        p = root() / key(data_dir)
        new = not p.exists()
        p.mkdir(parents=True, exist_ok=True)
        os.utime(p)                     # last used, for _prune
        if new:
            _prune(p.parent)
        return p
    except OSError:
        return None


UNUSED_DAYS = 14


def _prune(base: Path) -> None:
    """Delete cache directories not used for UNUSED_DAYS. Every data change,
    code fix and release makes a new one (~6 MB each) and the old one is
    never read again. Only names key() can produce are touched."""
    limit = time.time() - UNUSED_DAYS * 86400
    for d in base.iterdir():
        try:
            if (re.fullmatch(r"[0-9a-f]{16}", d.name) and d.is_dir()
                    and d.stat().st_mtime < limit):
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            continue


def _store(path: Path, write) -> None:
    """write(temporary path), then rename: another process (or a crash) never
    sees a half-written file. Failure leaves no file: the cache is optional."""
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        write(tmp)
        os.replace(tmp, path)
    except Exception:  # noqa: BLE001 - mixed-type column, read-only disk...
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def frame(cache_dir: Path | None, name: str, build) -> pd.DataFrame:
    """A DataFrame from the cache, or build() it and store it."""
    if cache_dir is not None:
        path = cache_dir / f"{name}.parquet"
        if path.exists():
            try:
                return pd.read_parquet(path)
            except Exception:  # noqa: BLE001 - a bad cache file is just rebuilt
                pass
    df = build()
    if cache_dir is not None:
        _store(cache_dir / f"{name}.parquet",
               lambda p: df.to_parquet(p, index=False))
    return df


def obj(cache_dir: Path | None, name: str, build):
    """A JSON-serialisable object from the cache, or build() and store it."""
    if cache_dir is not None:
        path = cache_dir / f"{name}.json"
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
    text = json.dumps(build(), default=_plain)
    if cache_dir is not None:
        _store(cache_dir / f"{name}.json",
               lambda p: p.write_text(text, encoding="utf-8"))
    return json.loads(text)


def _plain(v):
    """numpy scalars and other odd values -> JSON-able."""
    try:
        return v.item()
    except AttributeError:
        return str(v)
