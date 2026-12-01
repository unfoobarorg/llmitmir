"""Läufe, die ein Neustart von Home Assistant abbricht, hinterlassen einen Hinweis im Chat (HA-frei, getestet).

Fährt Home Assistant herunter (oder wird LLMitMir entladen), bricht ein laufender Auftrag ab – auch einer, der gerade auf
eine Freigabe-Karte wartet. Die Karten leben nur im Arbeitsspeicher und sind danach weg. Ohne Hinweis sah der Chat aus,
als hätte die Nachricht nie eine Antwort bekommen. Deshalb:

1. Bricht der Lauf beim Herunterfahren ab, schreibt er den Hinweis als Fehlermeldung in den Verlauf (``agent._run``).
2. Kam er nicht mehr dazu (Absturz, hart beendet), steht der Chat beim nächsten Laden noch auf „läuft“. Dann trägt
   ``heal`` den Hinweis nach (``Manager.user_store``) – genau einmal, weil der Chat danach auf „angehalten“ steht.

Der Text ist deutsch; die Oberfläche übersetzt ihn über ``locales/en.json`` (``tb``).
"""
from __future__ import annotations

from collections.abc import Callable

NOTE = "Durch einen Neustart von Home Assistant abgebrochen. Bitte die Nachricht noch einmal senden."
STATUS = "stopped"


def message(msg_id: str, created: float) -> dict:
    """Die Meldung im Verlauf: eine Antwort ohne Inhalt mit Fehler, wie andere abgebrochene Läufe auch."""
    return {"id": msg_id, "role": "assistant", "created": created, "content": "", "error": NOTE, "interrupted": True}


def stale(meta_chats: dict) -> list[str]:
    """Chats, die laut Übersicht noch laufen. Direkt nach dem Laden kann das kein echter Lauf sein."""
    return [cid for cid, c in meta_chats.items() if isinstance(c, dict) and c.get("status") == "running"]


def heal(chat: dict, new_id: Callable[[], str], created: float) -> dict | None:
    """Chat, der beim Laden noch auf „läuft“ steht: Hinweis anhängen und auf „angehalten“ setzen.

    Liefert die neue Meldung oder ``None``, wenn nichts zu tun war (der Lauf hatte schon selbst aufgeräumt)."""
    if chat.get("status") != "running":
        return None
    msgs = [m for m in chat.get("messages") or [] if not (m.get("streaming") and not m.get("content"))]
    for m in msgs:
        m.pop("streaming", None)  # eine halbe Antwort bleibt stehen, dreht sich aber nicht weiter
    msg = message(new_id(), created)
    msgs.append(msg)
    chat["messages"] = msgs
    chat["status"] = STATUS
    last = chat.get("last_run") if isinstance(chat.get("last_run"), dict) else {}
    chat["last_run"] = {**last, "status": STATUS, "error": NOTE, "finished": created, "interrupted": True}
    if chat.get("progress"):
        chat["progress"] = [dict(p, status="offen") if p.get("status") == "laeuft" else p for p in chat["progress"]]
    return msg
