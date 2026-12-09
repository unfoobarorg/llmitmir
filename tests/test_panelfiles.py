"""Auslieferung des Panel-Skripts (panelfiles.py) – ohne Home Assistant."""
from __future__ import annotations

import gzip
import os

from _lm import load

PF = load("panelfiles")


def _bundle(tmp_path, text: str) -> str:
    p = tmp_path / PF.BUNDLE
    p.write_text(text, encoding="utf-8")
    return str(p)


def test_hash_follows_content(tmp_path):
    _bundle(tmp_path, "console.log(1)")
    a = PF.prepare(str(tmp_path))
    _bundle(tmp_path, "console.log(2)")
    b = PF.prepare(str(tmp_path))
    assert a and b and a != b and len(a) == PF.HASH_LEN


def test_gzip_matches_current_bundle(tmp_path):
    path = _bundle(tmp_path, "alt " * 500)
    PF.prepare(str(tmp_path))
    _bundle(tmp_path, "neu " * 500)
    PF.prepare(str(tmp_path))
    # eine veraltete .gz lieferte sonst das alte Skript aus
    assert gzip.decompress(open(path + ".gz", "rb").read()).decode() == "neu " * 500
    assert open(path + ".hash", encoding="utf-8").read() == PF.content_hash(("neu " * 500).encode())


def test_unchanged_bundle_is_not_rewritten(tmp_path):
    path = _bundle(tmp_path, "x" * 1000)
    PF.prepare(str(tmp_path))
    os.utime(path + ".gz", (1, 1))
    PF.prepare(str(tmp_path))
    assert os.stat(path + ".gz").st_mtime == 1


def test_missing_bundle_gives_empty_hash(tmp_path):
    assert PF.prepare(str(tmp_path)) == ""
