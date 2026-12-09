"""Hintergründe (backgrounds.py): Muster, Emoji, eigene Bilder – ohne Home Assistant."""
from __future__ import annotations

import pytest

from _lm import load

BG = load("backgrounds")

NOW = 1_800_000_000.0


# ---------------------------------------------------------------- Beschreibung
def test_pattern_has_its_own_color_and_ignores_unknown_ones():
    assert BG.clean({"kind": "pattern", "pattern": "dots", "color": "Blue"}) == {"kind": "pattern", "pattern": "dots", "color": "blue"}
    assert BG.clean({"kind": "pattern", "pattern": "dots", "color": "#ff0000"}) == {"kind": "pattern", "pattern": "dots"}
    assert BG.clean({"kind": "pattern", "pattern": "dots", "color": None}) == {"kind": "pattern", "pattern": "dots"}


def test_pattern_needs_a_known_name_and_keeps_only_its_fields():
    assert BG.clean({"kind": "pattern", "pattern": "dots", "extra": 1}) == {"kind": "pattern", "pattern": "dots"}
    for name in BG.PATTERNS:
        assert BG.clean({"kind": "pattern", "pattern": name})["pattern"] == name
    for bad in ({"kind": "pattern"}, {"kind": "pattern", "pattern": "../x"}, {"kind": "pattern", "pattern": "Dots"}):
        with pytest.raises(ValueError):
            BG.clean(bad)


def test_no_background_is_none_and_nonsense_is_refused():
    assert BG.clean(None) is None and BG.clean({}) is None
    for bad in ("dots", ["pattern"], {"kind": "svg"}, {"kind": "url", "url": "https://example.org/x.png"}):
        with pytest.raises(ValueError):
            BG.clean(bad)


@pytest.mark.parametrize("emoji", ["🌿", "❤️", "👩‍🌾", "🇩🇪", "👍🏽", "☀️"])
def test_real_emoji_are_accepted(emoji):
    assert BG.clean({"kind": "emoji", "emoji": f"  {emoji} "}) == {"kind": "emoji", "emoji": emoji}


@pytest.mark.parametrize("text", ["", "a", "1", "Haus", "🌿a", "<b>", "🌿 🌿", "x" * 40, "🌿" * 20, chr(0x202E), "日本"])
def test_text_is_not_an_emoji(text):
    with pytest.raises(ValueError):
        BG.clean({"kind": "emoji", "emoji": text})


def test_image_background_needs_a_valid_id_and_a_known_image():
    ok = BG.clean({"kind": "image", "image": "0123456789ab"})
    assert ok == {"kind": "image", "image": "0123456789ab"}
    for bad in ("", "../etc/passwd", "0123456789AB", "0123456789abc", "zz"):
        with pytest.raises(ValueError):
            BG.clean({"kind": "image", "image": bad})
    with pytest.raises(ValueError):
        BG.check_image_known(ok, {})                      # nicht in der eigenen Ablage
    BG.check_image_known(ok, {"0123456789ab": {}})
    BG.check_image_known({"kind": "pattern", "pattern": "dots"}, {})   # Muster brauchen keine Ablage
    BG.check_image_known(None, {})


# ---------------------------------------------------------------- Höchstzahl und Index
def test_limit_is_clamped_and_zero_means_off():
    assert BG.clean_limit(None) == BG.MAX_IMAGES and BG.clean_limit("x") == BG.MAX_IMAGES
    assert BG.clean_limit(0) == 0 and BG.clean_limit(-5) == 0
    assert BG.clean_limit(5000) == BG.MAX_IMAGES_LIMIT and BG.clean_limit("7") == 7


def test_add_image_respects_the_limit_and_lists_newest_first():
    images: dict = {}
    with pytest.raises(ValueError):
        BG.add_image(images, "a" * 12, "x", 100, 100, 10, NOW, 0)         # aus
    BG.add_image(images, "a" * 12, "  Küche   hell ", 100, 80, 10, NOW, 2)
    BG.add_image(images, "b" * 12, "", 100, 80, 10, NOW + 1, 2)
    assert images["a" * 12]["name"] == "Küche hell" and images["b" * 12]["name"] == "Bild"
    with pytest.raises(ValueError):
        BG.add_image(images, "c" * 12, "x", 100, 80, 10, NOW + 2, 2)      # voll
    assert [i["id"] for i in BG.listing(images)] == ["b" * 12, "a" * 12]


def test_deleting_an_image_clears_it_everywhere_but_keeps_other_backgrounds():
    projects = {"p1": {"bg": {"kind": "image", "image": "i1"}}, "p2": {"bg": {"kind": "image", "image": "i2"}},
                "p3": {"bg": {"kind": "pattern", "pattern": "dots"}}, "p4": {}}
    sections = {"s1": {"bg": {"kind": "image", "image": "i1"}}}
    assert BG.drop_refs("i1", projects, sections) == 2
    assert projects["p1"]["bg"] is None and sections["s1"]["bg"] is None
    assert projects["p2"]["bg"]["image"] == "i2" and projects["p3"]["bg"]["pattern"] == "dots"
