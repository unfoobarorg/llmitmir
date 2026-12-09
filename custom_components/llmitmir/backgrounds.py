"""Hintergründe für Chats, Projekte und Sektionen in der Seitenleiste (rein, unit-getestet).

Ein Hintergrund (Feld ``bg``) ist eines von dreien:

- ``{"kind": "pattern", "pattern": "dots", "color": "blue"}`` – ein Muster in einer eigenen Farbe (``colors.py``, zwölf
  Grundfarben), unabhängig von der Farbmarke des Eintrags. Fehlt ``color`` (ältere Muster), gilt die Farbmarke des Eintrags;
- ``{"kind": "emoji", "emoji": "🌿"}`` – ein Emoji, das schwach gekachelt wird;
- ``{"kind": "image", "image": "<id>"}`` – ein eigenes Bild aus der Bildablage der Person.

Gespeichert wird nur diese Beschreibung, nie ein Farbwert: Wie der Hintergrund hell und dunkel aussieht und dass der Text
lesbar bleibt, entscheidet die Oberfläche (``frontend/src/backgrounds.ts``, getestet).

**Eigene Bilder** sind privat (nur die Person selbst) und werden beim Hochladen geprüft und neu kodiert: nur JPEG, PNG und
WebP (kein SVG, kein GIF), Kante höchstens 1024 px, als WebP gespeichert – dabei fallen Metadaten wie Ortsangaben weg.
Begründung und Grenzen: ADR 0011.
"""
from __future__ import annotations

import io
import re
import unicodedata
from typing import Any

from .colors import clean as clean_color

PATTERNS = ("solid", "dots", "stripes", "checks", "grid", "waves", "zigzag", "gradient")

MAX_IMAGES = 20                 # Standard: eigene Bilder je Person
MAX_IMAGES_LIMIT = 100          # Obergrenze, die der Admin einstellen kann
UPLOAD_MAX = 2 * 1024 * 1024    # Bytes eines hochgeladenen Bildes (nach dem Entpacken von base64)
EDGE_MAX = 1024                 # px: größere Bilder werden verkleinert
EDGE_MIN = 64                   # px: kleinere Bilder werden abgelehnt
PIXELS_MAX = 40_000_000         # Breite × Höhe: schützt vor „Dekompressionsbomben“
NAME_MAX = 60
EMOJI_MAX = 16                  # Zeichen (Folgen mit Zero-Width-Joiner sind lang)
IMAGE_ID = re.compile(r"^[0-9a-f]{12}$")
FORMATS = ("JPEG", "PNG", "WEBP")
EXT = "webp"


def clean_limit(value: Any) -> int:
    """Höchstzahl eigener Bilder je Person (Admin): 0 = Bilder aus, sonst höchstens ``MAX_IMAGES_LIMIT``."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return MAX_IMAGES
    return max(0, min(n, MAX_IMAGES_LIMIT))


def clean_name(value: Any) -> str:
    """Anzeigename eines Bildes: ohne Zeilenumbrüche, höchstens ``NAME_MAX`` Zeichen, sonst „Bild“."""
    return " ".join(str(value or "").split())[:NAME_MAX] or "Bild"


def clean_emoji(value: Any) -> str:
    """Genau ein Emoji (auch Folgen wie 👩‍🌾 oder Flaggen) oder ``""``. Buchstaben, Ziffern und Steuerzeichen sind keins."""
    s = str(value or "").strip()
    if not s or len(s) > EMOJI_MAX:
        return ""
    symbols = 0
    for ch in s:
        cat = unicodedata.category(ch)
        if cat == "So":
            symbols += 1
        elif not (cat in ("Sk", "Mn", "Me") or ch == "‍"):   # Hautton, Variantenwahl, Keycap, Zero-Width-Joiner
            return ""
    return s if symbols else ""


def image_path(image_id: str) -> str:
    """Dateiname eines Bildes in der Ablage (``files/background/img/``)."""
    return f"{image_id}.{EXT}"


def clean(bg: Any) -> dict | None:
    """Einen Hintergrund prüfen. ``None``/leer = keiner. Ungültiges: ``ValueError`` mit einer Meldung für die Person."""
    if not bg:
        return None
    if not isinstance(bg, dict):
        raise ValueError("Ungültiger Hintergrund")
    kind = bg.get("kind")
    if kind == "pattern":
        if bg.get("pattern") not in PATTERNS:
            raise ValueError("Unbekanntes Muster")
        out = {"kind": "pattern", "pattern": bg["pattern"]}
        color = clean_color(bg.get("color"))
        if color:
            out["color"] = color
        return out
    if kind == "emoji":
        e = clean_emoji(bg.get("emoji"))
        if not e:
            raise ValueError("Das ist kein Emoji")
        return {"kind": "emoji", "emoji": e}
    if kind == "image":
        iid = str(bg.get("image") or "")
        if not IMAGE_ID.match(iid):
            raise ValueError("Unbekanntes Bild")
        return {"kind": "image", "image": iid}
    raise ValueError("Ungültiger Hintergrund")


def check_image_known(bg: dict | None, images: dict[str, dict]) -> None:
    """Ein Bild-Hintergrund muss ein Bild aus der eigenen Ablage sein."""
    if bg and bg["kind"] == "image" and bg["image"] not in images:
        raise ValueError("Bild nicht gefunden")


def normalize_image(data: bytes) -> tuple[bytes, int, int]:
    """Hochgeladenes Bild prüfen und neu kodieren: (WebP-Bytes, Breite, Höhe). Fehler: ``ValueError`` mit Meldung.

    Nur JPEG, PNG, WebP (am Inhalt erkannt, nicht am Dateinamen); Mindestkante ``EDGE_MIN``, Kante höchstens ``EDGE_MAX``
    (verkleinert), Drehung nach EXIF angewendet, Transparenz auf Weiß, alle Metadaten fallen weg.
    """
    if len(data) > UPLOAD_MAX:
        raise ValueError("Das Bild ist größer als 2 MB")
    try:
        from PIL import Image, ImageOps
    except ImportError:
        raise ValueError("Bilder lassen sich hier nicht verarbeiten (Pillow fehlt)") from None
    try:
        im = Image.open(io.BytesIO(data))
        if im.format not in FORMATS:
            raise ValueError("Nur JPEG, PNG oder WebP sind erlaubt")
        if im.width * im.height > PIXELS_MAX:
            raise ValueError("Das Bild ist zu groß")
        if min(im.size) < EDGE_MIN:
            raise ValueError(f"Das Bild ist zu klein (mindestens {EDGE_MIN} Pixel)")
        im.load()
        im = ImageOps.exif_transpose(im) or im
        if im.mode in ("RGBA", "LA", "P"):
            rgba = im.convert("RGBA")
            base = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            im = Image.alpha_composite(base, rgba)
        im = im.convert("RGB")
        im.thumbnail((EDGE_MAX, EDGE_MAX))
        out = io.BytesIO()
        im.save(out, "WEBP", quality=80, method=4)
        return out.getvalue(), im.width, im.height
    except ValueError:
        raise
    except Exception:  # noqa: BLE001 – kaputte Dateien, Dekompressionsbomben, fehlender Encoder: alles dieselbe Meldung
        raise ValueError("Das Bild lässt sich nicht lesen") from None


def add_image(images: dict[str, dict], image_id: str, name: str, width: int, height: int, size: int, now: float,
              limit: int) -> dict:
    """Ein Bild in den Index der Person eintragen (Höchstzahl: ``limit``, 0 = aus)."""
    if limit <= 0:
        raise ValueError("Eigene Bilder sind ausgeschaltet")
    if len(images) >= limit:
        raise ValueError(f"Du hast schon {len(images)} Bilder – lösche zuerst eines")
    entry = {"id": image_id, "name": clean_name(name), "w": int(width), "h": int(height), "bytes": int(size), "created": now}
    images[image_id] = entry
    return entry


def listing(images: dict[str, dict]) -> list[dict]:
    """Die Bilder der Person, neueste zuerst."""
    return sorted(images.values(), key=lambda i: i.get("created") or 0, reverse=True)


def drop_refs(image_id: str, *holders: dict[str, dict]) -> int:
    """Ein gelöschtes Bild aus allen Einträgen (Projekte, Sektionen …) nehmen. Gibt die Zahl der geänderten zurück."""
    n = 0
    for h in holders:
        for item in h.values():
            bg = item.get("bg")
            if bg and bg.get("kind") == "image" and bg.get("image") == image_id:
                item["bg"] = None
                n += 1
    return n
