"""Datenklasse eingebauter Quellen (KI-Strategie E6, ADR-0032) – HA-frei.

Projekte, Zugänge und Konnektoren tragen ihre Klasse selbst (datenklasse.py). Eingebaute Quellen wie Seitenabruf, Dashboards
oder Home Assistant haben keine. Für sie gilt: **Es zählt, woher die Daten kommen.** Kann ein Werkzeug interne Daten liefern,
gilt der Chat danach als ``intern``. Die Regel je Werkzeug steht nur hier, in ``REGELN``:

- ``FREI``     hebt nichts an (öffentliche Quelle, keine fremden Daten oder eigene Regel an anderer Stelle)
- ``ZUGANG``   Klasse des benutzten Zugangs; ist keiner zu erkennen: ``intern``
- ``ORDNER``   Klasse der Ordner einer Code-Session (höchste); ist kein Zugang zu erkennen: ``intern``
- ``SELBST``   hängt vom Aufruf ab, das Werkzeug meldet es mit ``modellgate.beruehrt``. Meldet es nichts: ``intern``
- ``INTERN``   immer ``intern``

Ein Werkzeug **ohne Eintrag gilt als** ``intern``. Ein Test verlangt für jedes vorhandene einen Eintrag. Werkzeuge der
MCP-Server entstehen erst im Lauf und laufen immer über einen Zugang.

Ein Admin kann die Quellen in ``LOCKERBAR`` für alle lockern (``governance`` → ``quellen`` → ``gelockert``). Dann heben sie
nichts mehr an. Chats, die schon eine Klasse tragen, behalten sie. Eine Klasse am Projekt oder Zugang lockert das nie.

Angewendet wird alles in ``modellgate.py``, nur bei aktiver Gruppen-Policy.
"""
from __future__ import annotations

from typing import Any, NamedTuple

from . import datenklasse as DK
from .const import GOVERNANCE_KEY
from .selfdoc import ANZAHL, NAME, VOLL

PAKET = "quellen"
FREI, ZUGANG, ORDNER, SELBST, INTERN = "frei", "zugang", "ordner", "selbst", "intern"

# Quellen, die ein Admin lockern kann, mit ihrem Namen fürs Zugriffsprotokoll
NETZ, KACHELN, HOME_ASSISTANT = "eigenes_netz", "kacheln", "home_assistant"
LOCKERBAR = {NETZ: "Seiten im eigenen Netz", KACHELN: "Kacheln ohne Projekt", HOME_ASSISTANT: "Home Assistant"}


class Regel(NamedTuple):
    art: str
    quelle: str = ""   # Schlüssel aus LOCKERBAR, wenn ein Admin die Regel lockern kann


_FREI, _ZUGANG, _HA = Regel(FREI), Regel(ZUGANG), Regel(INTERN, HOME_ASSISTANT)
OHNE_EINTRAG = Regel(INTERN)

REGELN: dict[str, Regel] = {
    # Web: Die Suche fragt öffentliche Suchmaschinen; beim Abruf entscheidet die Adresse (netzlage.py)
    "web_search": _FREI,
    "web_fetch": Regel(SELBST, NETZ),
    "http_request": Regel(SELBST, NETZ),
    # Dashboards: Klasse des Projekts der Kachel. Die ändernden Werkzeuge geben nur Namen und Feldnamen zurück
    "dashboard_list": Regel(SELBST, KACHELN),
    "dashboard_get": Regel(SELBST, KACHELN),
    **dict.fromkeys(("dashboard_save", "dashboard_delete", "tile_save", "tile_delete", "dashboard_update"), _FREI),
    # Werkbank: hebt nichts an. Bekannte Restlücke: Ein Befehl kann selbst etwas aus dem eigenen Netz holen
    **dict.fromkeys(("shell", "werkbank_files", "werkbank_fetch", "werkbank_push"), _FREI),
    **dict.fromkeys(("ha_states", "ha_history", "ha_service", "ha_ws"), _HA),
    # Dienste, die nur über einen Zugang gehen: ``zugang`` ist dort Pflichtfeld (getestet)
    **dict.fromkeys(("dav_list", "dav_read", "dav_write", "dav_request", "caldav_events", "caldav_entry", "caldav_changes",
                     "ews_events", "ews_contacts", "ews_save",
                     "mail_folders", "mail_list", "mail_read", "mail_send", "mail_change",
                     "matrix_rooms", "matrix_read", "matrix_members", "matrix_search", "matrix_send"), _ZUGANG),
    # Code-Werkzeuge nennen nur den Ordner; den Zugang kennt die Session
    **dict.fromkeys(("code_list", "code_read", "code_write", "code_edit", "code_move", "code_delete", "code_status",
                     "code_branch", "code_ordner_zurueckgeben"), Regel(ORDNER)),
    # Der neue Ordner zählt als Ordner der Session, sobald er dazugehört (modellgate._live)
    "code_ordner_anfragen": _FREI,
    # Dateien: Klasse des Projekts, ohne Projekt die Nachfrage (dateifrage.py)
    **dict.fromkeys(("file_list", "file_read", "file_write"), _FREI),
    # LLMitMir selbst: Einzelheiten eines Projekts oder einer Aufgabe zählen mit deren Klasse; die Liste zeigt nur, was zur
    # Klasse des Chats passt, und hebt nichts an (Sicht)
    "llmitmir_info": Regel(SELBST),
    # Skills haben ihre eigene Sperre („Nur für interne Modelle“, datalock.py)
    **dict.fromkeys(("skill_load", "skill_file", "skill_save", "skill_delete", "task_save", "task_delete",
                     "credential_save", "credential_delete", "credentials_list", "konnektor_verbinden", "konnektor_skill"), _FREI),
    # Schreibstil: nur mit internen Modellen; ein genannter Zugang zählt trotzdem (modellgate.aus_aufruf)
    **dict.fromkeys(("style_collect", "style_analyze", "style_profile_save"), _FREI),
    # Teilaufgaben geben ihre Klasse selbst nach oben weiter (modellgate.merken)
    **dict.fromkeys(("unterchat_starten", "unterchat_nachricht", "unterchat_ergebnis", "unterchat_warten", "rueckfrage_stellen",
                     "ergebnis_melden", "zwischenprompt_einordnen"), _FREI),
    **dict.fromkeys(("notify", "progress_update", "task_result"), _FREI),
}


def regel(werkzeug: str) -> Regel:
    if werkzeug.startswith("mcp_"):
        return _ZUGANG
    return REGELN.get(werkzeug, OHNE_EINTRAG)


# ---------------------------------------------------------------------------------------------------------------------
# Lockern durch einen Admin


def gelockert(cfg: dict | None) -> frozenset[str]:
    """Für alle gelockerte Quellen. Unlesbares lockert nichts (fail closed)."""
    from . import governance as GV  # erst hier: governance.py lädt beim Import modellgate.py und damit dieses Modul

    werte = GV.einstellungen(cfg, PAKET).get("gelockert")
    return frozenset(x for x in werte if isinstance(x, str) and x in LOCKERBAR) if isinstance(werte, list) else frozenset()


def klasse(cfg: dict | None, quelle: str) -> str | None:
    """Klasse einer Quelle ohne eigene Angabe: ``intern``, gelockert ``None`` (hebt nichts an)."""
    return None if quelle in gelockert(cfg) else DK.INTERN


def setzen(cfg: dict, quelle: str, locker: bool) -> dict:
    """Neuer Inhalt von ``governance``; die anderen Pakete darunter bleiben."""
    if quelle not in LOCKERBAR:
        raise ValueError("Diese Quelle lässt sich nicht lockern.")
    neu = gelockert(cfg) | {quelle} if locker else gelockert(cfg) - {quelle}
    g = cfg.get(GOVERNANCE_KEY)
    return {**(g if isinstance(g, dict) else {}), PAKET: {"gelockert": [q for q in LOCKERBAR if q in neu]}}


def ansicht(cfg: dict | None) -> list[dict]:
    locker = gelockert(cfg)
    return [{"id": q, "gelockert": q in locker} for q in LOCKERBAR]


def protokoll(quelle: str, locker: bool) -> dict[str, Any]:
    return {"target": {"object": f"{LOCKERBAR[quelle]}: {'gelockert' if locker else 'gilt als intern'}"}, "outcome": "ok"}


# ---------------------------------------------------------------------------------------------------------------------
# Kacheln


def kachel_klasse(cfg: dict | None, kachel: dict, aufgabe: dict | None, projekte: dict, satz: dict | None) -> str | None:
    """Klasse einer Kachel: die ihres Projekts, ohne Projekt ``intern`` (lockerbar). ``None``: hebt nichts an.

    Nur strenger als das Projekt: Der Datensatz merkt sich die Klasse des Chats, der ihn schrieb (``boards.write_data``).
    Eine Kachel mit Daten aus Home Assistant ist erst frei, wenn auch Home Assistant gelockert ist."""
    pid = (aufgabe or {}).get("project_id")
    if pid:
        k = DK.projekt_klasse(projekte[pid]) if pid in projekte else DK.INTERN  # Projekt gelöscht: nicht raten
    else:
        k = klasse(cfg, KACHELN)
        if (kachel.get("source") or {}).get("type") == "ha":
            k = k or klasse(cfg, HOME_ASSISTANT)
    return DK.hoechste([x for x in (k, (satz or {}).get("klasse")) if x])


# ---------------------------------------------------------------------------------------------------------------------
# Bestandsliste (``llmitmir_info``, selfdoc.overview)


class Sicht:
    """Was die Bestandsliste in einem Chat zeigt, ohne dessen Klasse zu heben (entschieden am 30.12.2026): bis zur Klasse des
    Chats alles, Internes darüber nur mit Namen, Vertrauliches nur als Anzahl."""

    def __init__(self, cfg: dict, meta: dict, chat_klasse: str | None, nutzer: str = "",
                 kacheln: dict[tuple[str, str], str | None] | None = None):
        self.cfg, self.projekte, self.nutzer, self.kacheln = cfg, meta.get("projects") or {}, nutzer, kacheln or {}
        self.chat_klasse = chat_klasse or DK.OEFFENTLICH

    def stufe(self, klasse: str | None) -> str:
        k = klasse or DK.OEFFENTLICH  # None: gelockerte Quelle
        if DK.mindestens(self.chat_klasse, k):
            return VOLL
        return ANZAHL if k == DK.VERTRAULICH else NAME

    def projekt(self, p: dict) -> str:
        return self.stufe(DK.projekt_klasse(p))

    def aufgabe(self, t: dict) -> str:
        return self.stufe(DK.aufgabe_klasse(t, self.projekte))

    def zugang(self, c: dict) -> str:
        return self.stufe(DK.zugang_klasse(c, self.cfg))

    def skill(self, s: dict) -> str:
        """Skills haben keine Klasse. „Nur für interne Modelle“ zählt wie intern, sonst ginge die Beschreibung nach einem
        Wechsel des Modells mit dem Verlauf hinaus."""
        return self.stufe(DK.INTERN if s.get("internal_only") else None)

    def kachel(self, t: dict) -> str:
        return self.stufe(self.kacheln.get((self.nutzer, t.get("id") or ""), DK.INTERN))

    def dashboard(self, d: dict) -> str:
        """Ein Dashboard hat keine Klasse: Es zählt die höchste seiner Kacheln, ohne Kacheln ``intern``."""
        klassen = [self.kacheln.get((p.get("tile_owner") or "", p.get("tile_id") or ""), DK.INTERN) or DK.OEFFENTLICH
                   for p in d.get("placements") or []]
        return self.stufe(DK.hoechste(klassen) or DK.INTERN)
