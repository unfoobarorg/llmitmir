"""Werkbank: nur neue oder geänderte Dateien in die Sandbox kopieren (ohne Home Assistant, damit `tests/` es prüft).

Früher ging bei jeder Antwort, die die Werkbank nutzt, jede Chatdatei erneut nach ``/workspace/`` – eine 187-MB-Datei
also jedes Mal, und komplett im Arbeitsspeicher. Jetzt merkt sich ``SyncState`` je Chat, was schon drüben liegt
(Zieldatei → Größe und Änderungszeit der Quelle), und ``plan`` liefert nur, was fehlt oder sich geändert hat.

Im Zweifel wird kopiert: neue Sandbox (``created``), unbekannte Datei, geänderte Größe oder Zeit, oder die Datei fehlt
laut Auflistung der Sandbox (etwa weil ein Befehl sie gelöscht hat). Auflistung nicht lesbar → alles erneut.
"""
from __future__ import annotations

from dataclasses import dataclass, field

CHUNK = 1024 * 1024


@dataclass(frozen=True)
class Entry:
    """Eine Quelldatei und wohin sie in der Sandbox soll."""

    scope: str
    owner: str
    name: str
    target: str
    size: int
    modified: int

    @property
    def sig(self) -> tuple[int, int]:
        return (self.size, self.modified)


@dataclass
class SyncState:
    """Je Chat: Zieldatei → Signatur der Quelle, die zuletzt erfolgreich übertragen wurde."""

    sent: dict[str, tuple[int, int]] = field(default_factory=dict)

    def reset(self) -> None:
        self.sent.clear()


def remote_files(listing: dict | None) -> set[str] | None:
    """Pfade aller Dateien aus der Antwort von ``Werkbank.list``; ``None``, wenn sie unbrauchbar ist."""
    if not isinstance(listing, dict) or not isinstance(listing.get("items"), list):
        return None
    return {str(i.get("path")) for i in listing["items"] if isinstance(i, dict) and i.get("type") == "file"}


def plan(entries: list[Entry], state: SyncState, remote: set[str] | None) -> list[Entry]:
    """Die Dateien, die noch (oder wieder) in die Sandbox müssen."""
    todo = []
    for e in entries:
        if state.sent.get(e.target) == e.sig and remote is not None and e.target in remote:
            continue
        todo.append(e)
    return todo


def mark_sent(state: SyncState, e: Entry) -> None:
    state.sent[e.target] = e.sig


def forget_missing(state: SyncState, entries: list[Entry]) -> None:
    """Dateien, die es im Chat nicht mehr gibt, aus dem Merkzettel nehmen (in der Sandbox bleiben sie liegen)."""
    keep = {e.target for e in entries}
    for t in [t for t in state.sent if t not in keep]:
        del state.sent[t]


def skill_dir(name: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in name)
