"""„Enthält diese Datei interne Daten?“ – Nachfrage vor einem externen Modell (KI-Strategie, zu P0.4) – HA-frei.

Ein Chat **ohne Projekt** und ohne eingestufte Daten darf externe Modelle nutzen (modellgate.py). Eine hochgeladene Datei
trägt aber keine Datenklasse. Bevor sie an ein externes oder „unklar“ eingestuftes Modell geht, fragt der Lauf deshalb
die Person:

- **Ja** oder **Unsicher**: Der Chat gilt dauerhaft als ``intern``; ab da lehnt ``modellgate`` externe Modelle ab.
- **Nein**: weiter wie gewohnt. Die Antwort gilt für die gezeigten Dateien; später hochgeladene lösen eine neue Frage aus.
- **Keine Antwort**: Es geht nichts hinaus, der Lauf endet mit Grund. Ein „Erlauben“ aus älteren Oberflächen zählt nicht.

Gefragt wird im Lauf, unmittelbar vor dem Modellaufruf (``ToolContext.datei_frage``), nicht beim Hochladen: So gilt es
auch, wenn die Datei mit einem lokalen Modell kam und die Person danach wechselt, und für Teilaufgaben, die sich
die Dateien mit dem Hauptchat teilen. Offen ist eine Datei, die am Hauptchat als hochgeladen vermerkt ist oder an einer
Nachricht hängt und zu der es keine Antwort gibt. In Projekten gilt die Klasse des Projekts, mit lokalem Modell gibt es
keine Frage, ohne aktive Gruppen-Policy (ADR-0023) auch nicht.

**Tondateien** (``ton_offen``): Dieselbe Frage kommt, bevor eine Aufnahme aus dem Arbeitsbereich an eine externe
Spracherkennung geht (``tools/files.transcribe_audio``), auch mit lokalem Chatmodell und nur zu dieser Datei. Eine Antwort
gilt für beide Wege.

Die Antwort steht im Zugriffsprotokoll, ohne Inhalt und ohne Dateinamen.
"""
from __future__ import annotations

from typing import Any

KEY = "dateifrage"          # am Hauptchat: {"hochgeladen": [Name], "beantwortet": [Name]}
WERKZEUG = "datei_frage"    # ``tool`` der Karte (wie „more_steps“ kein Werkzeug des Modells)
JA, UNSICHER, NEIN = "datei_ja", "datei_unsicher", "datei_nein"
ANTWORTEN = (JA, UNSICHER, NEIN)
FRAGE = "Enthält diese Datei interne Daten?"
FRAGE_MEHRERE = "Enthalten diese Dateien interne Daten?"
OHNE_ANTWORT = ("Nicht gesendet: Offen ist noch, ob eine hochgeladene Datei interne Daten enthält. Ohne Antwort geht sie an "
                "kein externes Modell.")
OHNE_ANTWORT_TON = ("Nicht gesendet: Offen ist noch, ob die Tonaufnahme interne Daten enthält. Ohne Antwort geht sie an keine "
                    "externe Spracherkennung.")
_PROTOKOLL = {JA: "ja", UNSICHER: "unsicher", NEIN: "nein"}


def _liste(chat: dict | None, feld: str) -> list[str]:
    m = (chat or {}).get(KEY)
    werte = m.get(feld) if isinstance(m, dict) else None
    return [x for x in werte if isinstance(x, str)] if isinstance(werte, list) else []


def _anhaenge(chat: dict | None) -> list[str]:
    """Anhänge der Nachrichten, auch der wartenden: Ihre Dateien liegen schon im Arbeitsbereich."""
    out: list[str] = []
    for feld in ("messages", "queued"):
        msgs = (chat or {}).get(feld)
        for m in msgs if isinstance(msgs, list) else []:  # im Index steht hier nur die Anzahl
            out += [str(a) for a in m.get("attachments") or []]
    return out


def hochgeladen(chat: dict, name: str) -> None:
    """Eine neue Datei am Hauptchat vermerken. Ein früheres „Nein“ zu diesem Namen galt einer anderen Datei."""
    chat[KEY] = {"hochgeladen": [*[n for n in _liste(chat, "hochgeladen") if n != name], name],
                 "beantwortet": [n for n in _liste(chat, "beantwortet") if n != name]}


def beantwortet(chat: dict, namen: list[str]) -> None:
    """Die gezeigten Dateien sind beantwortet (bei „Ja“ sperrt danach die Klasse des Chats)."""
    chat[KEY] = {"hochgeladen": _liste(chat, "hochgeladen"),
                 "beantwortet": list(dict.fromkeys([*_liste(chat, "beantwortet"), *namen]))}


def offen(wurzel: dict | None, chat: dict | None = None) -> list[str]:
    """Dateien ohne Antwort: aus dem Hauptchat und, bei einer Teilaufgabe, aus ihren eigenen Nachrichten."""
    namen = [*_liste(wurzel, "hochgeladen"), *_anhaenge(wurzel), *(_anhaenge(chat) if chat is not wurzel else [])]
    fertig = set(_liste(wurzel, "beantwortet"))
    return [n for n in dict.fromkeys(namen) if n not in fertig]


def ton_offen(wurzel: dict | None, chat: dict | None, name: str, eingestuft: bool) -> list[str]:
    """Ist zu dieser Tondatei im Arbeitsbereich noch zu fragen? Hat die Person sie nicht selbst hochgeladen, zählt die Klasse
    ihrer Quelle, die dann schon am Chat steht (``eingestuft``). Ohne sie ist die Herkunft unklar: lieber fragen."""
    if name in _liste(wurzel, "beantwortet") or (eingestuft and name not in offen(wurzel, chat)):
        return []
    return [name]


def karte(namen: list[str], ton: bool = False) -> dict:
    """Angaben für ``Manager.ask_permission``. Die Namen sieht nur die Person in ihrem Chat. ``ton``: Es geht um die
    Spracherkennung, nicht um das Modell des Chats."""
    return {"tool": WERKZEUG, "label": FRAGE if len(namen) == 1 else FRAGE_MEHRERE, "icon": "lock", "dateien": list(namen),
            **({"ton": True} if ton else {})}


def entscheidung(decision: str) -> str:
    """Antwort auf die Karte. Alles Unbekannte (auch „once“/„always“) ist keine Antwort und damit eine Ablehnung."""
    return decision if decision in (*ANTWORTEN, "skip") else "deny"


def protokoll(antwort: str, anzahl: int) -> dict[str, Any]:
    """Felder für das Zugriffsprotokoll (``audit.EV_RULE``): Antwort und Anzahl, nie Dateinamen."""
    frei = antwort == NEIN
    return {"tool": WERKZEUG, "target": {"object": f"Interne Daten in der Datei: {_PROTOKOLL.get(antwort, 'keine Antwort')}"},
            "outcome": "ok" if frei else "denied", "decision": "once" if frei else "denied", "count": anzahl}
