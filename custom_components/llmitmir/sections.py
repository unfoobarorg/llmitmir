"""Sektionen in der Seitenleiste (rein, unit-getestet).

Eine Sektion ist nur eine Gruppierung zum Sortieren: Sie fasst **Projekte** und **Chats ohne Projekt** zusammen
und gibt ihnen einen gemeinsamen Platz in der Seitenleiste. Sie hat keine Anweisungen, Rechte oder Kosten.

- Sektionen gehören der Person selbst (``meta["sections"]``, wie ``projects``) und sind nicht verschachtelt.
- Ein Eintrag gehört zu höchstens einer Sektion: Feld ``section_id`` an Projekt und Hauptchat.
- Chats **in** einem Projekt haben kein eigenes ``section_id``; sie stehen mit ihrem Projekt in dessen Sektion.
- Löscht man eine Sektion, bleiben Projekte und Chats erhalten und werden lose.
- Ob eine Sektion auf- oder zugeklappt ist, steht in ``open`` und gilt auf allen Geräten der Person.
"""
from __future__ import annotations

from typing import Any

MAX_SECTIONS = 30      # je Person
NAME_MAX = 60          # Zeichen
KEYS = ("name", "color", "open")
MODES = ("chat", "code")
CODE_KINDS = ("code", "cowork")


def clean_mode(value: Any) -> str:
    """``"code"`` oder ``"chat"`` (alles andere, auch fehlend, ist Chat)."""
    return "code" if value == "code" else "chat"


def mode_of(item: dict | None) -> str:
    """Modus eines Projekts oder einer Sektion: ohne Feld gilt Chat."""
    return clean_mode((item or {}).get("mode"))


def chat_mode(chat: dict | None) -> str:
    """Modus eines Chats: Code-Sessions (auch frühere Coworks) gehören zu Code, alles andere zu Chat."""
    return "code" if (chat or {}).get("kind") in CODE_KINDS else "chat"


def migrate_modes(meta: dict) -> int:
    """Einmal beim Laden: jedem Projekt und jeder Sektion einen Modus geben (Chat | Code, ADR-0016).

    Ein Projekt, in dem nur Code-Sessions liegen, geht nach Code, alles andere (auch leere) nach Chat. Eine Sektion folgt
    ihrem Inhalt: Liegen nur Code-Projekte und Code-Sessions darin, geht sie nach Code, sonst nach Chat. Es wird nur das
    Feld ``mode`` gesetzt; nichts wird gelöscht oder umgehängt. Gibt die Zahl der Änderungen zurück (``modes_done`` merkt sich den Lauf).
    """
    if meta.get("modes_done"):
        return 0
    chats = [c for c in (meta.get("chats") or {}).values() if c.get("kind") != "task_run" and not c.get("parent_id")]
    projects, sections = meta.get("projects") or {}, meta.get("sections") or {}
    n = 0
    for pid, p in projects.items():
        mine = [c for c in chats if c.get("project_id") == pid]
        p["mode"] = "code" if mine and all(chat_mode(c) == "code" for c in mine) else "chat"
        n += 1
    for sid, s in sections.items():
        modes = {mode_of(p) for p in projects.values() if p.get("section_id") == sid}
        modes |= {chat_mode(c) for c in chats if c.get("section_id") == sid and not c.get("project_id")}
        s["mode"] = "code" if modes == {"code"} else "chat"
        n += 1
    meta["modes_done"] = True
    return n + 1


def clean_name(value: Any) -> str:
    """Name ohne Zeilenumbrüche und überzählige Leerzeichen, höchstens ``NAME_MAX`` Zeichen."""
    return " ".join(str(value or "").split())[:NAME_MAX]


def ordered(sections: dict[str, dict]) -> list[dict]:
    """Die Sektionen in der Reihenfolge der Seitenleiste (Platz, dann Anlegezeit, dann Name)."""
    return sorted(sections.values(), key=lambda s: (s.get("order") or 0, s.get("created") or 0, s.get("name") or ""))


def save(sections: dict[str, dict], data: dict, new_id: str, now: float, color_clean) -> dict:
    """Legt eine Sektion an oder ändert sie. ``data`` darf ``id``, ``name``, ``color``, ``open`` enthalten.

    Gibt die gespeicherte Sektion zurück; bei Fehlern ``ValueError`` mit einer Meldung für die Person.
    ``color_clean`` ist ``colors.clean`` (Farbmarke oder ``""``).
    """
    sid = str(data.get("id") or "")
    old = sections.get(sid)
    if sid and old is None:
        raise ValueError("Sektion nicht gefunden")
    is_new = old is None
    if old is None:
        if len(sections) >= MAX_SECTIONS:
            raise ValueError(f"Mehr als {MAX_SECTIONS} Sektionen sind nicht möglich")
        sid = new_id
        last = max((s.get("order") or 0 for s in sections.values()), default=0)
        old = {"id": sid, "created": now, "order": last + 1, "open": True, "color": ""}
    sec = dict(old)
    if is_new or "name" in data:
        name = clean_name(data.get("name", sec.get("name")))
        if not name:
            raise ValueError("Name fehlt")
        sec["name"] = name
    if "color" in data:
        sec["color"] = color_clean(data.get("color"))
    if "open" in data:
        sec["open"] = bool(data.get("open"))
    if is_new:
        sec["mode"] = clean_mode(data.get("mode"))   # später ändert nur ``mode/set`` den Modus (der Inhalt zieht mit)
    sec["updated"] = now
    sections[sec["id"]] = sec
    return sec


def move(sections: dict[str, dict], sid: str, step: int) -> list[dict]:
    """Eine Sektion um ``step`` Plätze verschieben (-1 hoch, +1 runter) und die Plätze neu durchzählen."""
    if sid not in sections:
        raise ValueError("Sektion nicht gefunden")
    order = [s["id"] for s in ordered(sections)]
    i = order.index(sid)
    j = max(0, min(len(order) - 1, i + int(step)))
    order.insert(j, order.pop(i))
    return reorder(sections, order)


def reorder(sections: dict[str, dict], ids: list[str]) -> list[dict]:
    """Reihenfolge setzen. Unbekannte IDs fallen weg, fehlende Sektionen rücken ans Ende (nichts geht verloren)."""
    seen: list[str] = []
    for i in ids:
        if i in sections and i not in seen:
            seen.append(i)
    seen += [s["id"] for s in ordered(sections) if s["id"] not in seen]
    for n, sid in enumerate(seen, 1):
        sections[sid]["order"] = n
    return ordered(sections)


def order_projects(projects: dict[str, dict], ids: list[str]) -> list[str]:
    """Reihenfolge der Projekte in der Seitenleiste von Hand setzen (Ziehen). Ein Projekt ohne ``order`` steht hinter allen
    mit; ``ids`` bekommen die Plätze 1, 2, 3 …, Unbekanntes und Doppeltes fällt weg. Gibt die gesetzten IDs zurück."""
    seen: list[str] = []
    for i in ids:
        if i in projects and i not in seen:
            seen.append(i)
    for n, pid in enumerate(seen, 1):
        projects[pid]["order"] = n
    return seen


def check_assign(sections: dict[str, dict], sid: str, item_mode: str) -> None:
    """Ein Eintrag gehört nur in eine Sektion seines Modus."""
    if sid and mode_of(sections.get(sid)) != item_mode:
        raise ValueError("Die Sektion gehört zum anderen Modus – wähle eine Sektion aus dem aktuellen Modus")


def valid(sections: dict[str, dict], sid: Any) -> str:
    """Eine vorhandene Sektions-ID oder ``""`` (keine Sektion)."""
    s = str(sid or "")
    return s if s in sections else ""


def release(sections: dict[str, dict], projects: dict[str, dict], sid: str) -> None:
    """Sektion löschen: Projekte darin werden lose. Die Chats (eigene Dateien) setzt der Aufrufer zurück, siehe ``members``."""
    sections.pop(sid, None)
    for p in projects.values():
        if p.get("section_id") == sid:
            p["section_id"] = ""


def members(chats: dict[str, dict], sid: str) -> list[str]:
    """IDs der Chats (Index ``meta["chats"]``), die direkt in der Sektion liegen."""
    return [cid for cid, c in chats.items() if c.get("section_id") == sid]
