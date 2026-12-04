"""Hochladen in Teilen: Reihenfolge, fehlende Teile, Wiederholung, Grenze und Aufräumen (uploadparts.py)."""
from __future__ import annotations

import os
import time

import pytest
from _lm import load

UP = load("uploadparts")


def _send(base, uid, parts, order, **kw):
    """Schickt die Teile in `order`; das letzte Teil (höchster Index) wie die Oberfläche zum Schluss."""
    last = len(parts) - 1
    out = None
    for i in order:
        out = UP.store_part(str(base), uid, str(i), parts[i], i == last, **kw)
    return out


def test_parts_out_of_order_are_put_together_by_index(tmp_path):
    parts = [bytes([i]) * (10 + i) for i in range(6)]
    size, whole = _send(tmp_path, "abc", parts, [0, 3, 1, 4, 2, 5])
    assert whole == b"".join(parts)
    assert size == len(whole)
    assert not os.path.exists(tmp_path / "abc")  # weggeräumt


def test_sequential_like_older_clients_still_works(tmp_path):
    parts = [b"a" * 5, b"b" * 5, b"c"]
    assert _send(tmp_path, "alt", parts, [0, 1, 2])[1] == b"aaaaabbbbbc"


def test_partial_answer_reports_received_bytes(tmp_path):
    size, whole = UP.store_part(str(tmp_path), "x1", "0", b"12345", False)
    assert (size, whole) == (5, None)
    size, whole = UP.store_part(str(tmp_path), "x1", "2", b"67", False)
    assert (size, whole) == (7, None)


def test_missing_part_is_an_error_not_a_broken_file(tmp_path):
    UP.store_part(str(tmp_path), "luecke", "0", b"a", False)
    UP.store_part(str(tmp_path), "luecke", "2", b"c", False)
    with pytest.raises(UP.PartError) as err:
        UP.store_part(str(tmp_path), "luecke", "3", b"d", True)
    assert err.value.status == 400
    assert "1 Teil" in str(err.value)
    assert not os.path.exists(tmp_path / "luecke")


def test_repeated_part_replaces_instead_of_appending_twice(tmp_path):
    UP.store_part(str(tmp_path), "rep", "0", b"aa", False)
    UP.store_part(str(tmp_path), "rep", "1", b"bb", False)
    UP.store_part(str(tmp_path), "rep", "1", b"bb", False)  # Antwort ging verloren, Oberfläche wiederholt
    assert UP.store_part(str(tmp_path), "rep", "2", b"c", True)[1] == b"aabbc"


def test_index_zero_starts_over(tmp_path):
    UP.store_part(str(tmp_path), "neu", "0", b"alt", False)
    UP.store_part(str(tmp_path), "neu", "1", b"alt", False)
    UP.store_part(str(tmp_path), "neu", "0", b"N", False)
    assert UP.store_part(str(tmp_path), "neu", "1", b"E", True)[1] == b"NE"


def test_limit_over_all_parts(tmp_path):
    UP.store_part(str(tmp_path), "gross", "0", b"x" * 60, False, max_total=100)
    with pytest.raises(UP.PartError) as err:
        UP.store_part(str(tmp_path), "gross", "1", b"x" * 60, False, max_total=100)
    assert err.value.status == 413
    assert not os.path.exists(tmp_path / "gross")


def test_default_limit_is_400_mb():
    assert UP.MAX_TOTAL == 400 * 1024 * 1024


def test_invalid_index_and_id(tmp_path):
    with pytest.raises(UP.PartError):
        UP.store_part(str(tmp_path), "ok", "-1", b"a", False)
    with pytest.raises(UP.PartError):
        UP.store_part(str(tmp_path), "ok", "zwei", b"a", False)
    with pytest.raises(UP.PartError):
        UP.store_part(str(tmp_path), "../..", "0", b"a", False)
    assert UP.clean_id("a/b.c-d_e") == "abc-d_e"


def test_index_zero_sweeps_stale_uploads(tmp_path):
    # abgebrochener Upload (neue Form) und Rest der früheren Form, beide älter als einen Tag
    UP.store_part(str(tmp_path), "abgebrochen", "0", b"a", False)
    (tmp_path / "frueher.part").write_bytes(b"x")
    UP.store_part(str(tmp_path), "frisch", "0", b"a", False)
    old = time.time() - 2 * 24 * 3600
    for p in (tmp_path / "abgebrochen", tmp_path / "frueher.part"):
        os.utime(p, (old, old))
    UP.store_part(str(tmp_path), "naechster", "0", b"a", False)
    assert not (tmp_path / "abgebrochen").exists()
    assert not (tmp_path / "frueher.part").exists()
    assert (tmp_path / "frisch").exists()  # läuft vielleicht noch
    assert (tmp_path / "naechster").exists()
