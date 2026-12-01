"""Auslieferung des Panel-Skripts: Inhalts-Hash für den Browser-Cache und vorkomprimierte Fassungen.

Das Panel ist ein einziges Skript von rund 1,4 MB. Bisher kam es ohne Cache-Header und unkomprimiert: Jedes Öffnen fragte
nach, und über das Handy-Netz gingen die vollen 1,4 MB.

- **Hash**: Die Adresse des Skripts trägt neben der Version (``v``, liest ``version.ts``) einen Hash des Inhalts (``h``).
  Ändert sich das Skript, ändert sich die Adresse – der Browser darf es deshalb lange zwischenspeichern.
- **Vorkomprimiert**: Neben das Skript kommen ``.gz`` (und ``.br``, wenn das Paket ``brotli`` da ist). aiohttp liefert
  eine solche Datei statt des Originals aus, wenn der Browser die Kodierung annimmt. Sie entstehen beim Start von Home
  Assistant und werden nicht eingecheckt. Eine Merkdatei (``.hash``) hält fest, zu welchem Inhalt sie gehören; passt sie
  nicht, werden sie neu geschrieben – eine veraltete ``.gz`` würde sonst ein altes Skript ausliefern.

Ohne Home Assistant; blockierend (im Executor aufrufen).
"""
from __future__ import annotations

import gzip
import hashlib
import logging
import os

_LOGGER = logging.getLogger(__name__)

BUNDLE = "llmitmir-panel.js"
HASH_LEN = 12


def content_hash(data: bytes) -> str:
    """Kurzer Hash des Inhalts für die Adresse."""
    return hashlib.sha256(data).hexdigest()[:HASH_LEN]


def _brotli():
    try:
        import brotli  # type: ignore[import-not-found]  # kommt mit aiohttp[speedups], nicht überall
    except ImportError:
        return None
    return brotli


def _write(path: str, data: bytes) -> None:
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)


def _drop(path: str) -> None:
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def prepare(folder: str, name: str = BUNDLE) -> str:
    """Hash des Skripts zurückgeben und die komprimierten Fassungen auf diesen Stand bringen.

    Schlägt das Schreiben fehl (Ordner schreibgeschützt), bleiben keine veralteten Fassungen liegen: Dann geht das
    Skript eben unkomprimiert hinaus, wie bisher. Fehlt das Skript, ist der Hash leer.
    """
    path = os.path.join(folder, name)
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return ""
    digest = content_hash(data)
    mark = path + ".hash"
    try:
        with open(mark, encoding="utf-8") as fh:
            done = fh.read().strip()
    except OSError:
        done = ""
    br = _brotli()
    if done == digest and os.path.exists(path + ".gz") and (br is None or os.path.exists(path + ".br")):
        return digest
    try:
        _drop(mark)
        _write(path + ".gz", gzip.compress(data, compresslevel=9, mtime=0))
        if br is not None:
            _write(path + ".br", br.compress(data))
        else:
            _drop(path + ".br")
        _write(mark, digest.encode())
    except OSError as e:
        _LOGGER.debug("Panel-Skript nicht vorkomprimiert: %s", e)
        for ext in (".gz", ".br", ".hash"):
            try:
                _drop(path + ext)
            except OSError:
                pass
    return digest
