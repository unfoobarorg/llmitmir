"""Rechte-Rollen (KI-Strategie P0.23, HA-frei).

Rechte-Rollen schalten Funktionen frei. Sie sind **getrennt** von den Org-Rollen aus ADR-0013 (Etiketten ohne Rechte)
und vom Berichtsweg (ADR-0025, Option 4). Im Code heißen sie deshalb immer „Rechte-Rolle“.

Rollen (Namen vorläufig, ADR-0025):

- ``nutzung``      Chat, Lesen, eigene Freigaben. Hat jede Person mit Zugriff auf LLMitMir (``Manager.allowed``);
                   sie wird nicht vergeben.
- ``erweitert``    Code-Sessions, geplante Aufgaben, Werkbank. Bei aktiver Gruppen-Policy ohne diese Rolle gesperrt.
- ``freigabe``     darf Anträge der Vier-Augen-Prüfung bestätigen (ADR-0027). **Nur die Rolle**: Den Freigabeweg baut ein
                   anderes Paket (Frage 9 ist offen).
- ``admin``        Policy, Konnektoren, Modellzulassung. Abgeleitet aus dem Admin von Home Assistant, nicht vergebbar –
                   so bleiben alle Admin-Prüfungen (``is_admin``) die einzige Quelle.
- ``datenschutz``  Datenschutz/Audit: Protokoll nur lesen und exportieren. Die Durchsetzung gehört zum Protokoll
                   (``audit.py``, eigene Spur); hier nur die Rolle. Ein Admin kann sie sich nicht selbst geben.

**Zuordnung** durch Admins (WS-Befehl ``governance/rechte/save``, ``ws_governance.py``): je Person, je Einheit des
Organisationsbaums (alle Mitglieder) und als Standard für alle. Rollen addieren sich (Vereinigung) – anders als die
Grenzen der Gruppen-Policy, bei denen die strengste gewinnt: Eine Rolle gibt etwas, eine Grenze nimmt etwas.

Mitglieder einer Einheit sind die Personen mit dieser Stammeinheit, auch in Teams darunter. **Leitungen zählen nicht**
(ADR-0013: Leitung gibt keine Rechte) – anders als bei den Grenzen in ``gruppenpolicy.py``, wo die strengere Regel für
eine Leitung nur einschränkt.

**Geltungsbereich** (ADR-0023): Die Sperre wirkt nur bei aktiver Gruppen-Policy (``gruppenpolicy``, Hauptschalter).
Ohne sie ändert sich nichts. Rechte-Rollen vergrößern nie die Sicht auf Daten anderer Personen.

Speicherort: Admin-Konfiguration ``governance`` → ``rechte``::

    {"standard": [Rolle], "personen": {Benutzer-ID: [Rolle]}, "gruppen": {Einheit: [Rolle]}}

Durchsetzung:

- Code-Sessions und geplante Aufgaben: ``sperre(cfg, person, art)`` einmal am Anfang eines Laufs (``Manager._run``).
- Werkbank: Prüfung am Prüfpunkt ``vor_werkzeug`` (``governance.py``), angemeldet in ``governance_anmelden``.
"""
from __future__ import annotations

import re
from typing import Any

from . import gruppenpolicy as GP
from . import org as ORG
from .const import GOVERNANCE_KEY

# governance.py lädt dieses Modul beim eigenen Import (PAKETE); deshalb hier kein Import von governance auf
# Modulebene, sonst wäre die Reihenfolge der Importe entscheidend.

PAKET = "rechte"   # Unterschlüssel unter ``governance``
PUNKT = "lauf_start"   # Ort der Sperre im Zugriffsprotokoll („lauf_start: rechte“); die Werkbank steht unter vor_werkzeug

NUTZUNG, ERWEITERT, FREIGABE, ADMIN, DATENSCHUTZ = "nutzung", "erweitert", "freigabe", "admin", "datenschutz"
ROLLEN = (NUTZUNG, ERWEITERT, FREIGABE, ADMIN, DATENSCHUTZ)
ZUWEISBAR = (ERWEITERT, FREIGABE, DATENSCHUTZ)   # nutzung hat jede Person mit Zugriff, admin kommt aus Home Assistant
NAMEN = {NUTZUNG: "Nutzung", ERWEITERT: "Erweitert", FREIGABE: "Freigabe", ADMIN: "Admin",
         DATENSCHUTZ: "Datenschutz/Audit"}

MAX_PERSONEN = 2000
_PERSON = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")
_EINHEIT = re.compile(r"^[a-z0-9_-]{1,40}$")

# Arten eines Laufs (audit.agent_kind) bzw. Funktionen, die ohne „Erweitert“ gesperrt sind – mit Hinweis
CODE, AUFGABE, WERKBANK = "code", "task", "werkbank"
HINWEIS = {
    CODE: "Code-Sessions brauchen die Rechte-Rolle „Erweitert“. Ein Admin kann sie dir zuordnen.",
    AUFGABE: "Geplante Aufgaben brauchen die Rechte-Rolle „Erweitert“. Ein Admin kann sie der Person zuordnen, der "
             "die Aufgabe gehört.",
    WERKBANK: "Die Werkbank braucht die Rechte-Rolle „Erweitert“. Ein Admin kann sie dir zuordnen.",
}
# Werkzeuge der Werkbank (tools/werkbank.py, Gruppe „werkbank“; ein Test vergleicht beide Seiten)
WERKBANK_WERKZEUGE = frozenset({"shell", "werkbank_files", "werkbank_fetch", "werkbank_push"})


def leer() -> dict:
    return {"standard": [], "personen": {}, "gruppen": {}}


# ---------------------------------------------------------------------------------------------------------------------
# Prüfen


def _rollen(raw: Any, wo: str) -> list[str]:
    if not isinstance(raw, (list, tuple)):
        raise ValueError(f"Rechte-Rollen {wo}: eine Liste erwartet.")
    out: list[str] = []
    for r in raw:
        r = str(r or "").strip().lower()
        if not r:
            continue
        if r not in ZUWEISBAR:
            if r in (NUTZUNG, ADMIN):
                raise ValueError(f"Rechte-Rolle „{NAMEN[r]}“ wird nicht vergeben ({wo}).")
            raise ValueError(f"Unbekannte Rechte-Rolle „{r[:40]}“ ({wo}).")
        if r not in out:
            out.append(r)
    return [r for r in ZUWEISBAR if r in out]


def clean(raw: Any, org: dict | None = None) -> dict:
    """Zuordnungen aus der Admin-Oberfläche prüfen. Mit ``org`` müssen die Einheiten dort existieren.

    Personen ohne Rolle und Einheiten ohne Rolle fallen weg (leere Liste = nichts vergeben)."""
    raw = raw if isinstance(raw, dict) else {}
    out = leer()
    out["standard"] = _rollen(raw.get("standard") or [], "Standard")
    personen = raw.get("personen") or {}
    gruppen = raw.get("gruppen") or {}
    if not isinstance(personen, dict) or not isinstance(gruppen, dict):
        raise ValueError("Rechte-Rollen: Zuordnungen je Person und je Einheit erwartet.")
    if len(personen) > MAX_PERSONEN:
        raise ValueError(f"Rechte-Rollen: höchstens {MAX_PERSONEN} Personen.")
    for uid, rollen in personen.items():
        uid = str(uid or "").strip()
        if not _PERSON.match(uid):
            raise ValueError("Rechte-Rollen: ungültige Kennung einer Person.")
        if r := _rollen(rollen, "Person"):
            out["personen"][uid] = r
    einheiten = (org or {}).get("units") or {}
    for uid, rollen in gruppen.items():
        uid = str(uid or "").strip()
        if not _EINHEIT.match(uid) or (org is not None and uid not in einheiten):
            raise ValueError(f"Rechte-Rollen für eine Einheit, die es nicht gibt („{uid[:40]}“).")
        if r := _rollen(rollen, "Einheit"):
            out["gruppen"][uid] = r
    return out


def stored(raw: Any) -> dict:
    """Die gespeicherten Zuordnungen. Unlesbar heißt: keine vergebenen Rollen (fail closed – eine Rolle gibt Rechte)."""
    if not isinstance(raw, dict) or not raw:
        return leer()
    try:
        return clean(raw)
    except ValueError:
        return leer() | {"beschaedigt": True}


def einstellungen(cfg: dict | None) -> dict:
    """Die Zuordnungen aus der Admin-Konfiguration (``governance`` → ``rechte``)."""
    g = (cfg or {}).get(GOVERNANCE_KEY)
    return stored(g.get(PAKET) if isinstance(g, dict) else None)


# ---------------------------------------------------------------------------------------------------------------------
# Rollen einer Person


def einheiten_der_person(org: dict, person: str) -> list[str]:
    """Einheiten, deren Rollen die Person bekommt: die Stammeinheit und alle darüber. Leitungen zählen nicht."""
    if not (org or {}).get("enabled"):
        return []
    units = (org or {}).get("units") or {}
    out: list[str] = []
    uid = ORG.home_unit(org, person)
    while uid and uid in units and uid not in out:
        out.append(uid)
        uid = units[uid].get("parent")
    return out


def rollen(cfg: dict | None, person: str, *, ist_admin: bool = False) -> list[str]:
    """Rechte-Rollen von ``person`` (Benutzer-ID), in fester Reihenfolge. ``nutzung`` immer (Zugriff prüft der
    Aufrufer), ``admin`` nur mit ``ist_admin`` (Admin von Home Assistant)."""
    e = einstellungen(cfg)
    hat = {NUTZUNG, *e["standard"], *e["personen"].get(person, [])}
    org = ORG.stored((cfg or {}).get("org"))
    for uid in einheiten_der_person(org, person):
        hat.update(e["gruppen"].get(uid, []))
    if ist_admin:
        hat.add(ADMIN)
    return [r for r in ROLLEN if r in hat]


def herkunft(cfg: dict | None, person: str) -> dict[str, list[str]]:
    """Je vergebener Rolle, woher sie kommt (``standard``, ``person``, ``einheit:<id>``) – für die Admin-Ansicht."""
    e = einstellungen(cfg)
    out: dict[str, list[str]] = {}
    for r in e["standard"]:
        out.setdefault(r, []).append("standard")
    for r in e["personen"].get(person, []):
        out.setdefault(r, []).append("person")
    org = ORG.stored((cfg or {}).get("org"))
    for uid in einheiten_der_person(org, person):
        for r in e["gruppen"].get(uid, []):
            out.setdefault(r, []).append(f"einheit:{uid}")
    return out


def aktiv(cfg: dict | None) -> bool:
    """Wirken die Rechte-Rollen? Nur bei eingeschalteter Gruppen-Policy (ADR-0023)."""
    return bool(GP.einstellungen(cfg)["aktiv"])


def sperre(cfg: dict | None, person: str, art: str) -> str | None:
    """Hinweis, wenn ``art`` (``code``, ``task``, ``werkbank``) für ``person`` gesperrt ist, sonst ``None``.

    Gesperrt nur bei aktiver Gruppen-Policy und ohne Rolle „Erweitert“. Andere Arten (Chat, Gespräch, Teilaufgabe,
    Kachel) sperrt diese Prüfung nie."""
    if art not in HINWEIS or not aktiv(cfg):
        return None
    if ERWEITERT in rollen(cfg, person):
        return None
    return HINWEIS[art]


# ---------------------------------------------------------------------------------------------------------------------
# Zuordnung durch Admins


def selbst_vergeben(alt_cfg: dict | None, neu_cfg: dict | None, admin: str) -> bool:
    """Bekäme ``admin`` durch die Änderung selbst die Rolle Datenschutz/Audit (direkt, über eine Einheit oder den
    Standard)? Das ist nicht erlaubt (ADR-0025, offene Frage; Vorschlag: nicht selbst)."""
    return DATENSCHUTZ in rollen(neu_cfg, admin) and DATENSCHUTZ not in rollen(alt_cfg, admin)


def aenderungen(alt: dict, neu: dict) -> list[dict]:
    """Je geänderte Zuordnung ein Eintrag für das Zugriffsprotokoll (Ereignis ``admin_action``).

    Nennt Ziel (Standard, Person-ID, Einheit) und die Rollen davor und danach – keine Namen, kein Grund."""
    alt, neu = stored(alt), stored(neu)
    out: list[dict] = []

    def eintrag(wer: str, a: list[str], n: list[str]) -> None:
        if sorted(a) == sorted(n):
            return
        plus = [r for r in n if r not in a]
        minus = [r for r in a if r not in n]
        teile = [*(f"+{r}" for r in plus), *(f"-{r}" for r in minus)]
        out.append({"target": {"object": f"Rechte-Rollen: {wer}: {' '.join(teile)}"[:120]}, "outcome": "ok"})

    eintrag("Standard", alt["standard"], neu["standard"])
    for uid in sorted(set(alt["personen"]) | set(neu["personen"])):
        eintrag(f"Person {uid}", alt["personen"].get(uid, []), neu["personen"].get(uid, []))
    for uid in sorted(set(alt["gruppen"]) | set(neu["gruppen"])):
        eintrag(f"Einheit {uid}", alt["gruppen"].get(uid, []), neu["gruppen"].get(uid, []))
    return out


def mit_einstellungen(cfg: dict | None, neu: dict) -> dict:
    """Eine Kopie von ``cfg`` mit neuen Zuordnungen (zum Prüfen vor dem Speichern)."""
    cfg = dict(cfg or {})
    g = cfg.get(GOVERNANCE_KEY)
    cfg[GOVERNANCE_KEY] = {**(g if isinstance(g, dict) else {}), PAKET: neu}
    return cfg


# ---------------------------------------------------------------------------------------------------------------------
# Prüfpunkt vor_werkzeug: Werkbank


def _cfg(lauf) -> dict:
    """Admin-Konfiguration aus dem Lauf (``ToolContext.manager.config.data``). Fehlt sie, wirft das – und der
    Prüfpunkt sperrt (fail closed)."""
    data = lauf.kontext.manager.config.data
    if not isinstance(data, dict):
        raise TypeError("Admin-Konfiguration fehlt")
    return data


def _vor_werkzeug(lauf, werkzeug: str, argumente: dict):
    from . import governance as GV

    if werkzeug not in WERKBANK_WERKZEUGE:
        return None
    why = sperre(_cfg(lauf), lauf.user_id, WERKBANK)
    return GV.gesperrt(why.rstrip(".")) if why else None  # der Prüfpunkt hängt selbst einen Satz an


def governance_anmelden() -> None:
    from . import governance as GV

    GV.anmelden(GV.VOR_WERKZEUG, PAKET, _vor_werkzeug, reihenfolge=10)
