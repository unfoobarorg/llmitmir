"""Zwischenspeicher für Exchange, nur im Arbeitsspeicher (ADR-0018).

Je Person und Konto, mit Ablaufzeit: Ordnerliste, gelesene Mails, Suchergebnisse. Nichts davon landet auf der
Platte; ein Neustart leert alles. Schreibt ein Werkzeug (verschieben, markieren, senden), wird der Speicher des
Kontos geleert – danach ist wieder der Server die Quelle.

Ohne Home Assistant testbar: Die Uhr kommt als Argument.
"""
from __future__ import annotations

from collections import OrderedDict
from typing import Any

TTL = 900.0          # 15 Minuten für Ordnerliste und gelesene Mails
TTL_SEARCH = 120.0   # Suchergebnisse kürzer: neue Mails sollen bald auftauchen
MAX_ENTRIES = 300    # je Person und Konto; die ältesten fallen zuerst heraus


class Cache:
    def __init__(self) -> None:
        self._data: OrderedDict[str, tuple[float, Any]] = OrderedDict()

    def get(self, key: str, now: float) -> Any:
        hit = self._data.get(key)
        if hit is None:
            return None
        if hit[0] <= now:
            self._data.pop(key, None)
            return None
        self._data.move_to_end(key)
        return hit[1]

    def put(self, key: str, value: Any, now: float, ttl: float = TTL) -> None:
        self._data[key] = (now + ttl, value)
        self._data.move_to_end(key)
        while len(self._data) > MAX_ENTRIES:
            self._data.popitem(last=False)

    def clear(self) -> None:
        self._data.clear()

    def __len__(self) -> int:
        return len(self._data)


_CACHES: dict[str, Cache] = {}


def for_account(person: str, account: str) -> Cache:
    key = f"{person}|{account}"
    if key not in _CACHES:
        _CACHES[key] = Cache()
    return _CACHES[key]


def drop(person: str, account: str) -> None:
    """Nach einer Änderung im Postfach: alles dieses Kontos vergessen (für alle Personen, die es nutzen)."""
    for key in [k for k in _CACHES if k.endswith(f"|{account}")]:
        _CACHES[key].clear()


def reset() -> None:
    """Für Tests und beim Entladen."""
    _CACHES.clear()
