"""Miniaturen verarbeiteter Bilder im Chat (Rückmeldung L1, 30.11.2026).

Liest ein Werkzeug ein Foto oder einen Screenshot (``file_read``, Nextcloud, Code-Ordner, Webseite …), merkt sich der
Werkzeugschritt eine kleine Vorschau. Die Oberfläche zeigt sie rechts neben der Antwort; ein Klick zeigt das Bild groß
und wo es verarbeitet wurde.

- Die Vorschau entsteht aus dem Bild, das das Werkzeug ohnehin gelesen hat – nichts wird nachgeladen, keine fremde
  Adresse, kein neuer Datenweg. Sie liegt als ``data:``-Adresse im Werkzeugschritt des Chats der Person.
- Sie geht nie an ein Modell (``api_messages`` übernimmt nur den Inhalt eines Werkzeugschritts).
- Klein und begrenzt: höchstens ``MAX_SIDE`` Pixel, JPEG, höchstens ``MAX_PER_STEP`` je Schritt.
- Liegt das Bild als Datei im Arbeitsbereich oder Projekt, merkt sich der Schritt zusätzlich, welche – dann öffnet ein
  Klick das Original.

Ohne Home Assistant; Pillow wird erst beim Verkleinern geladen.
"""
from __future__ import annotations

import base64
import io
from typing import Any

MAX_SIDE = 480          # längste Seite der Vorschau in Pixeln (scharf genug für die Großansicht auf dem Handy)
QUALITY = 70            # JPEG-Qualität der Vorschau
MAX_BYTES = 120_000     # größere Vorschauen werden verworfen (der Chat soll klein bleiben)
MAX_PER_STEP = 4        # so viele Bilder merkt sich ein Werkzeugschritt höchstens
PREFIX = "data:image/jpeg;base64,"


def preview_jpeg(data: bytes, max_side: int = MAX_SIDE, quality: int = QUALITY) -> bytes:
    """Verkleinerte JPEG-Vorschau eines Bildes (blockierend – im Executor aufrufen)."""
    from PIL import Image

    im = Image.open(io.BytesIO(data))
    im = im.convert("RGB")
    im.thumbnail((max_side, max_side))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=quality, optimize=True)
    return b.getvalue()


def entry(name: str, jpeg: bytes, source: dict | None = None) -> dict | None:
    """Eintrag für den Werkzeugschritt: Name, Vorschau als ``data:``-Adresse und – falls bekannt – die Datei
    (``scope`` „chat“ oder „project“, ``owner``, ``name``). None, wenn die Vorschau zu groß oder leer ist."""
    if not jpeg or len(jpeg) > MAX_BYTES:
        return None
    out: dict[str, Any] = {"name": str(name or "").rsplit("/", 1)[-1][:200],
                           "src": PREFIX + base64.b64encode(jpeg).decode("ascii")}
    if source and source.get("scope") in ("chat", "project") and source.get("owner") and source.get("name"):
        out["file"] = {"scope": source["scope"], "owner": str(source["owner"]), "name": str(source["name"])}
    return out


def add(found: list[dict], item: dict | None) -> None:
    """Eintrag merken (höchstens ``MAX_PER_STEP``, gleiche Vorschau nur einmal)."""
    if item and len(found) < MAX_PER_STEP and all(x.get("src") != item["src"] for x in found):
        found.append(item)


def clean(items: Any) -> list[dict]:
    """Nur gültige Einträge weitergeben: Vorschau als JPEG-``data:``-Adresse, nie eine fremde Adresse."""
    out = []
    for x in items if isinstance(items, list) else []:
        if isinstance(x, dict) and isinstance(x.get("src"), str) and x["src"].startswith(PREFIX):
            out.append(x)
    return out[:MAX_PER_STEP]
