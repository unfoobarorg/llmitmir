"""Dateien, die ein Werkzeug im Chat angelegt oder geändert hat – damit der Verlauf sie anklickbar zeigen kann.

``file_write`` und ``werkbank_fetch`` legen Dateien im Arbeitsbereich des Chats ab. Bisher stand davon nur ein JSON-Text
im Werkzeugschritt; die Oberfläche zeigte keinen Link und keine Karte. Jetzt merkt sich der Schritt zusätzlich, welche
Datei er angelegt (``erstellt``) oder überschrieben (``geändert``) hat (Feld ``files``). Daraus bauen Verlauf und
Session Rail ihre Dateikarten (``frontend/src/chatfiles.ts``).

- Nur Dateinamen im Arbeitsbereich dieses Chats – kein Pfad außerhalb, kein Inhalt, keine Adresse. Geöffnet wird die
  Datei über den bestehenden Weg (Betrachter, ``/api/llmitmir/files``) mit denselben Rechteprüfungen wie bei Uploads.
- Das Feld geht nie an ein Modell (``api_messages`` übernimmt nur den Inhalt eines Werkzeugschritts).

Ohne Home Assistant.
"""
from __future__ import annotations

from typing import Any

from . import diffs as DF

ERSTELLT = "erstellt"
GEAENDERT = "geändert"
AKTIONEN = (ERSTELLT, GEAENDERT)
MAX_PER_STEP = 20


def action(existing: list[str] | set[str], name: str) -> str:
    """Neue Datei oder eine vorhandene überschrieben?"""
    return GEAENDERT if name in set(existing) else ERSTELLT


def note(found: Any, name: str, aktion: str, size: int | None = None) -> None:
    """Datei im laufenden Werkzeugaufruf vormerken (``found`` ist ``ctx.files_seen``; sonst nichts tun)."""
    if not isinstance(found, list) or not name or aktion not in AKTIONEN:
        return
    for e in found:  # dieselbe Datei im selben Schritt zweimal: ein Eintrag, „erstellt“ bleibt „erstellt“
        if e["name"] == name:
            e["size"] = size if size is not None else e.get("size")
            return
    found.append({"name": name, "aktion": aktion, **({"size": int(size)} if size is not None else {})})


def clean(found: list[dict]) -> list[dict]:
    """Für den Werkzeugschritt: höchstens ``MAX_PER_STEP`` Einträge, nur bekannte Felder."""
    out = []
    for e in found or []:
        name = e.get("name")
        if not isinstance(name, str) or not name or e.get("aktion") not in AKTIONEN:
            continue
        item = {"name": name, "aktion": e["aktion"]}
        if isinstance(e.get("size"), int):
            item["size"] = e["size"]
        out.append(item)
        if len(out) >= MAX_PER_STEP:
            break
    return out


async def save(ctx, name: str, data: bytes, unique: bool = False) -> dict:
    """Datei im Arbeitsbereich des Chats ablegen und im Werkzeugschritt vormerken.

    Einziger Weg für Werkzeuge, die dem Chat eine Datei hinzufügen: Er liefert die Antwort von ``async_write_file``
    (``name``, ``size``) und ergänzt ``aktion`` – bei ``unique`` ist die Datei immer neu. Textdateien kommen
    zusätzlich in den Diff des Schritts (``diffs.py``); Binärdateien zeigt schon die Dateikarte.
    """
    vorher = {} if unique else {f["name"]: f.get("size") for f in await ctx.store.async_list_files("chat", ctx.files_id)}
    alt: bytes | int | None = None
    text = DF.textual(data)
    if text and name in vorher:
        size = vorher[name]
        alt = size if isinstance(size, int) and size > DF.TEXT_MAX else await ctx.store.async_read_file("chat", ctx.files_id, name)
    info = await ctx.store.async_write_file("chat", ctx.files_id, name, data, unique=unique)
    aktion = action(list(vorher), info["name"])
    note(getattr(ctx, "files_seen", None), info["name"], aktion, info.get("size"))
    if text:
        DF.note(ctx, DF.WORKSPACE, info["name"], alt, data)
    return {**info, "aktion": aktion}
