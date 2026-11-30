"""Eigene Hintergrundbilder prüfen und neu kodieren (backgrounds.normalize_image) – braucht Pillow, daher hier."""
from __future__ import annotations

import io

import pytest

from custom_components.llmitmir import backgrounds as BG


def _png(size=(300, 200), mode="RGB", color=(200, 30, 30)):
    from PIL import Image

    buf = io.BytesIO()
    Image.new(mode, size, color).save(buf, "PNG")
    return buf.getvalue()


def test_image_is_checked_shrunk_and_recoded_as_webp():
    pil = pytest.importorskip("PIL.Image")
    out, w, h = BG.normalize_image(_png((3000, 1500)))
    assert (w, h) == (1024, 512)
    im = pil.open(io.BytesIO(out))
    assert im.format == "WEBP" and im.size == (1024, 512)
    out, w, h = BG.normalize_image(_png((300, 200)))
    assert (w, h) == (300, 200)                                  # kleine Bilder werden nicht vergrößert


def test_jpeg_and_webp_are_accepted_too():
    pil = pytest.importorskip("PIL.Image")
    for fmt in ("JPEG", "WEBP"):
        buf = io.BytesIO()
        pil.new("RGB", (200, 200), (10, 120, 200)).save(buf, fmt)
        assert BG.normalize_image(buf.getvalue())[1:] == (200, 200)


def test_transparency_goes_onto_white():
    pil = pytest.importorskip("PIL.Image")
    out, _w, _h = BG.normalize_image(_png((100, 100), "RGBA", (255, 0, 0, 0)))
    px = pil.open(io.BytesIO(out)).convert("RGB").getpixel((50, 50))
    assert min(px) > 240


def test_metadata_does_not_survive():
    pil = pytest.importorskip("PIL.Image")
    im = pil.new("RGB", (200, 200), (0, 100, 0))
    exif = pil.Exif()
    exif[0x010F] = "Kamera"                                      # Hersteller
    exif[0x8825] = {1: "N", 2: (50.0, 0.0, 0.0)}                 # GPS-Abschnitt
    buf = io.BytesIO()
    im.save(buf, "JPEG", exif=exif)
    assert b"Kamera" in buf.getvalue()
    out, _w, _h = BG.normalize_image(buf.getvalue())
    assert b"Kamera" not in out and len(pil.open(io.BytesIO(out)).getexif()) == 0


@pytest.mark.parametrize("name,data", [
    ("svg", b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'),
    ("html", b"<html><script>alert(1)</script></html>"),
    ("leer", b""),
    ("text", b"kein Bild" * 50),
    ("abgeschnitten", b"\x89PNG\r\n\x1a\n" + b"\x00" * 20),
])
def test_files_that_are_not_images_are_refused(name, data):
    pytest.importorskip("PIL")
    with pytest.raises(ValueError):
        BG.normalize_image(data)


def test_gif_is_refused_even_if_it_is_a_real_image():
    pil = pytest.importorskip("PIL.Image")
    buf = io.BytesIO()
    pil.new("RGB", (200, 200), (1, 2, 3)).save(buf, "GIF")
    with pytest.raises(ValueError, match="JPEG, PNG oder WebP"):
        BG.normalize_image(buf.getvalue())


def test_too_small_too_big_and_too_many_pixels_are_refused():
    pytest.importorskip("PIL")
    with pytest.raises(ValueError, match="zu klein"):
        BG.normalize_image(_png((63, 500)))
    with pytest.raises(ValueError, match="2 MB"):
        BG.normalize_image(b"\x00" * (BG.UPLOAD_MAX + 1))
    old = BG.PIXELS_MAX
    BG.PIXELS_MAX = 10_000
    try:
        with pytest.raises(ValueError, match="zu groß"):
            BG.normalize_image(_png((300, 200)))
    finally:
        BG.PIXELS_MAX = old
