"""Kurze Kennungen für Exchange-IDs – damit das Modell nichts Langes abschreiben muss.

Eine EWS-ItemId ist rund 150 Zeichen Base64, die Ordner-ID rund 120. Kleinere Modelle schreiben solche Ketten nicht
zuverlässig ab: Sie lassen den sich wiederholenden Mittelteil weg, und Exchange antwortet mit „Id is malformed“
(beobachtet am 04.12.2026). Deshalb bekommt das Modell statt der ID eine kurze Kennung wie ``m4k2q7xa``:

- Sie entsteht aus einem Hash der ID und des Kontos – dieselbe Mail bekommt also immer dieselbe Kennung, auch nach
  einem Neustart. Die Abbildung Kennung → ID steht nur im Arbeitsspeicher (ADR-0019, nichts aus dem Postfach auf
  die Platte); nach einem Neustart entsteht sie beim nächsten ``mail_list`` von selbst neu.
- Das erste Zeichen sagt die Art: ``m`` Mail, ``o`` Ordner, ``t`` Termin, ``k`` Kontakt.
- Eingaben dürfen die kurze Kennung oder die volle ID sein. Eine volle ID, deren Längenangaben nicht zum Inhalt
  passen (Mittelteil fehlt), wird vor dem SOAP-Aufruf erkannt und mit einer klaren Meldung abgelehnt.

Ohne Home Assistant testbar.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import re
from collections import OrderedDict

LENGTH = 8           # Zeichen einer Kennung, Art-Buchstabe eingeschlossen
MAX_PER_ACCOUNT = 20_000  # je Konto; die ältesten fallen zuerst heraus (eine Abbildung ist rund 250 Bytes)
KINDS = {"mail": "m", "ordner": "o", "termin": "t", "kontakt": "k"}
_SHORT = re.compile(r"^[motk][a-z2-7]{%d,%d}$" % (LENGTH - 1, LENGTH + 3))

_MAPS: dict[str, OrderedDict[str, str]] = {}


class UnknownId(ValueError):
    """Kennung unbekannt oder ID verstümmelt – der Text geht so ans Modell."""


def _code(account: str, full: str, kind: str, size: int) -> str:
    digest = hashlib.sha256(f"{account}\n{full}".encode()).digest()
    return KINDS[kind] + base64.b32encode(digest).decode().lower()[:size - 1]


def short(account: str, full: str, kind: str = "mail") -> str:
    """Kurze Kennung zu einer vollen ID (und merken). Leeres bleibt leer."""
    full = str(full or "")
    if not full:
        return full
    table = _MAPS.setdefault(account, OrderedDict())
    for size in range(LENGTH, LENGTH + 4):  # bei einer (sehr seltenen) Kollision ein Zeichen länger
        code = _code(account, full, kind, size)
        known = table.get(code)
        if known is None or known == full:
            table[code] = full
            table.move_to_end(code)
            while len(table) > MAX_PER_ACCOUNT:
                table.popitem(last=False)
            return code
    return full  # praktisch ausgeschlossen; dann eben die volle ID


def looks_short(value: str) -> bool:
    return bool(_SHORT.match(str(value or "").strip()))


def hint(value: str, what: str = "mail_list") -> str:
    shown = value if len(value) <= 24 else value[:12] + "…" + value[-6:]
    return (f"Kennung „{shown}“ unbekannt – {what} erneut aufrufen und die Kennung (uid) unverändert übernehmen.")


def damaged(value: str) -> bool:
    """Ist das eine EWS-ID, deren Längenangaben nicht zum Inhalt passen?

    Aufbau einer EWS-ID (Base64): 1 Byte Komprimierung (0), 1 Byte Art, 2 Bytes Länge (little endian) und so viele
    Zeichen Postfachkennung, 1 Byte Verarbeitungshinweis, 2 Bytes Länge und so viele Bytes Eintrags-ID. Fehlt in der
    Mitte etwas, ist der Rest kürzer als angekündigt. Was sich nicht als solche ID lesen lässt, gilt nicht als
    verstümmelt – darüber entscheidet dann der Server.
    """
    text = str(value or "").strip()
    if len(text) < 16:
        return False
    try:
        raw = base64.b64decode(text + "=" * (-len(text) % 4), validate=True)
    except (binascii.Error, ValueError):
        return False
    if len(raw) < 4 or raw[0] != 0:
        return False
    head = int.from_bytes(raw[2:4], "little")
    if not 0 < head <= 255:
        return False
    box = raw[4:4 + head]
    if len(box) < head:
        return True
    if not all(32 <= b < 127 for b in box):  # keine Postfachkennung in Klartext: anderer Aufbau, nicht prüfen
        return False
    rest = raw[4 + head:]
    if len(rest) < 3:
        return True
    entry = int.from_bytes(rest[1:3], "little")
    return len(rest) - 3 < entry


def resolve(account: str, value: str, what: str = "mail_list") -> str:
    """Kurze Kennung oder volle ID → volle ID. Unbekannte Kennung oder verstümmelte ID: ``UnknownId``."""
    text = str(value or "").strip()
    table = _MAPS.get(account) or {}
    if text in table:
        table.move_to_end(text)  # type: ignore[attr-defined]
        return table[text]
    if looks_short(text) or damaged(text):
        raise UnknownId(hint(text, what))
    return text


def reset() -> None:
    """Für Tests und beim Entladen."""
    _MAPS.clear()


def knows(account: str, code: str) -> bool:
    """Ist diese Kennung für das Konto in der Tabelle?"""
    return str(code or "").strip() in (_MAPS.get(account) or {})


def size(account: str) -> int:
    """Wie viele Kennungen die Tabelle des Kontos hält – 0 heißt: seit dem Start noch nichts gelistet."""
    return len(_MAPS.get(account) or {})
