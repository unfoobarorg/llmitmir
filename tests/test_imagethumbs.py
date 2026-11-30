"""Miniaturen verarbeiteter Bilder (imagethumbs.py): klein, nur data:-JPEG, Datei nur aus Arbeitsbereich/Projekt."""
from __future__ import annotations

import base64
import io

import pytest
from _lm import load

IT = load("imagethumbs")


def _png(w: int, h: int) -> bytes:
    Image = pytest.importorskip("PIL.Image")
    b = io.BytesIO()
    Image.new("RGB", (w, h), (200, 30, 30)).save(b, "PNG")
    return b.getvalue()


def test_preview_is_a_small_jpeg():
    Image = pytest.importorskip("PIL.Image")
    jpg = IT.preview_jpeg(_png(2000, 1000))
    im = Image.open(io.BytesIO(jpg))
    assert im.format == "JPEG" and max(im.size) == IT.MAX_SIDE and len(jpg) < IT.MAX_BYTES


def test_entry_keeps_only_workspace_or_project_files():
    e = IT.entry("ordner/foto.png", b"\xff\xd8abc", {"scope": "chat", "owner": "c1", "name": "foto.png"})
    assert e["name"] == "foto.png" and e["src"].startswith("data:image/jpeg;base64,")
    assert base64.b64decode(e["src"].split(",", 1)[1]) == b"\xff\xd8abc"
    assert e["file"] == {"scope": "chat", "owner": "c1", "name": "foto.png"}
    assert "file" not in IT.entry("x.png", b"\xff", {"scope": "skill", "owner": "s", "name": "x.png"})
    assert "file" not in IT.entry("x.png", b"\xff", None)
    assert IT.entry("x.png", b"", None) is None
    assert IT.entry("x.png", b"x" * (IT.MAX_BYTES + 1), None) is None


def test_add_limits_and_deduplicates():
    found: list[dict] = []
    for i in range(6):
        IT.add(found, IT.entry(f"{i}.png", bytes([i + 1]), None))
    IT.add(found, IT.entry("doppelt.png", bytes([1]), None))
    IT.add(found, None)
    assert len(found) == IT.MAX_PER_STEP and [x["name"] for x in found] == ["0.png", "1.png", "2.png", "3.png"]


def test_clean_lets_only_data_jpegs_through():
    good = IT.entry("a.png", b"\xff", None)
    bad = [{"src": "https://example.org/a.png"}, {"src": "javascript:alert(1)"}, "x", {"name": "ohne"}]
    assert IT.clean([good, *bad]) == [good]
    assert IT.clean(None) == []
