"""Hochladen in Teilen, ohne Home Assistant (testbar in tests/).

Die Oberfläche schickt große Dateien in Stücken (`upload_id`, `index`, `last`), weil Reverse-Proxys Anfragen oft auf
1 MB begrenzen. Mehrere Stücke gehen gleichzeitig auf die Reise; sie kommen also nicht unbedingt in der
richtigen Reihenfolge an. Darum liegt jedes Stück als eigene Datei `<index>.part` im Ordner der Upload-ID, und erst
das letzte Stück setzt die Datei nach Index zusammen.

Regeln (die Oberfläche hält sie ein, ältere Oberflächen schicken ohnehin alles nacheinander):
- Stück 0 kommt zuerst und allein. Es räumt einen alten Ordner derselben ID und liegengebliebene Uploads weg.
- Das letzte Stück (`last=1`) kommt erst, wenn alle anderen bestätigt sind. Fehlt dann ein Stück, gibt es einen
  Fehler statt einer kaputten Datei.
- Ein wiederholtes Stück (Netz weg nach dem Schreiben) ersetzt seine Datei, statt doppelt angehängt zu werden.
"""

from __future__ import annotations

import os
import re
import shutil
import time

MAX_TOTAL = 400 * 1024 * 1024  # ganze Datei
STALE_SECONDS = 24 * 3600  # liegengebliebene Uploads (abgebrochen, Netz weg) nach einem Tag wegräumen


class PartError(Exception):
    """Fehler beim Zusammensetzen; `status` ist der HTTP-Status für die Antwort."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def clean_id(upload_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "", str(upload_id or ""))[:40]


def _index(value: str) -> int:
    try:
        i = int(str(value).strip())
    except ValueError:
        raise PartError("Ungültiger Teil-Index") from None
    if i < 0 or i > 100000:
        raise PartError("Ungültiger Teil-Index")
    return i


def _size(directory: str) -> int:
    total = 0
    with os.scandir(directory) as it:
        for e in it:
            if e.is_file() and e.name.endswith(".part"):
                total += e.stat().st_size
    return total


def sweep(base: str, keep: str = "", now: float | None = None) -> None:
    """Liegengebliebene Uploads entfernen: Ordner und alte `.part`-Dateien (frühere Form), älter als einen Tag."""
    if not os.path.isdir(base):
        return
    limit = (now if now is not None else time.time()) - STALE_SECONDS
    with os.scandir(base) as it:
        entries = list(it)
    for e in entries:
        if e.name == keep:
            continue
        try:
            if e.stat().st_mtime >= limit:
                continue
            if e.is_dir():
                shutil.rmtree(e.path, ignore_errors=True)
            elif e.name.endswith(".part"):
                os.remove(e.path)
        except OSError:
            pass


def store_part(base: str, upload_id: str, index: str, data: bytes, last: bool,
               max_total: int = MAX_TOTAL) -> tuple[int, bytes | None]:
    """Ein Stück ablegen. Gibt (bisher empfangene Bytes, ganze Datei oder None) zurück.

    Die ganze Datei kommt nur beim letzten Stück zurück; dann ist der Ordner schon weggeräumt."""
    uid = clean_id(upload_id)
    if not uid:
        raise PartError("Ungültige Upload-ID")
    i = _index(index)
    directory = os.path.join(base, uid)
    if i == 0:
        shutil.rmtree(directory, ignore_errors=True)
        sweep(base, keep=uid)
    os.makedirs(directory, exist_ok=True)
    target = os.path.join(directory, f"{i}.part")
    tmp = target + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, target)
    size = _size(directory)
    if size > max_total:
        shutil.rmtree(directory, ignore_errors=True)
        raise PartError(f"Datei zu groß (max. {max_total // (1024 * 1024)} MB)", 413)
    if not last:
        return size, None
    missing = [n for n in range(i) if not os.path.isfile(os.path.join(directory, f"{n}.part"))]
    if missing:
        shutil.rmtree(directory, ignore_errors=True)
        raise PartError(f"Upload unvollständig: {len(missing)} Teil(e) fehlen, bitte erneut hochladen")
    out = bytearray()
    for n in range(i + 1):
        with open(os.path.join(directory, f"{n}.part"), "rb") as fh:
            out += fh.read()
    shutil.rmtree(directory, ignore_errors=True)
    return len(out), bytes(out)
