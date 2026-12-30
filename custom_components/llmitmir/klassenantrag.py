"""Datenklasse lockern nur über einen Admin (KI-Strategie, Entscheidung E1 zu ADR-0023) – HA-frei.

Gilt nur bei aktiver Gruppen-Policy, für Projekte und eigene Zugänge:

- **Strenger** stellt jede Person selbst.
- **Lockerer** stellt nur ein Admin. Verglichen wird die wirksame Klasse: Ohne Angabe gilt ``intern``, ``öffentlich`` ist
  also auch dort eine Lockerung, ebenso bei einem neuen Eintrag.
- Die Person stellt einen **Antrag** mit kurzer Begründung. Bis zur Genehmigung gilt die bisherige Klasse.

Der Antrag liegt am Projekt bzw. Zugang (``klassenantrag``), höchstens einer je Eintrag; ein neuer ersetzt den alten::

    {"id": "…", "von": "intern", "nach": "oeffentlich", "grund": "…", "am": 1766500000.0,
     "stand": "offen" | "genehmigt" | "abgelehnt", "entschieden_am": …, "entschieden_von": "<HA-Benutzer-ID>"}

Er beschreibt genau den Stand, den der Admin sieht: Ändert sich vorher die Klasse oder der Server eines Zugangs, verfällt
der Antrag samt Entscheidung. Die Marke eines Chats (``datalock.klasse_merken``) bleibt von einer Genehmigung unberührt.

Konnektoren gehören dem Admin; ihre Zugänge erben die Klasse und kommen hier nicht vor. Ins Zugriffsprotokoll gehen Name
und Klassen, nie die Begründung. Aufgerufen aus ``manage.py``, ``ws.py``, ``http.py`` (Import) und ``ws_governance.py``.
"""
from __future__ import annotations

from typing import Any, Iterable

from . import configrev as CR
from . import credentials as C
from . import datenklasse as DK

FELD = "klassenantrag"
PROJEKT, ZUGANG = "projekt", "zugang"
ARTEN = (PROJEKT, ZUGANG)
SAMMLUNG = {PROJEKT: "projects", ZUGANG: "credentials"}  # Ort in den Daten der Person
_NAMEN = {PROJEKT: "Projekt", ZUGANG: "Zugang"}

OFFEN, GENEHMIGT, ABGELEHNT = "offen", "genehmigt", "abgelehnt"
GRUND_MIN, GRUND_MAX = 5, 300


class NurAdmin(CR.Conflict):
    """Eine Person wollte lockern. Als ``Conflict``, damit Auto-Save den gültigen Stand neu lädt, statt den abgelehnten
    Wert stehen zu lassen und bei jeder weiteren Änderung wieder zu scheitern."""

    def __init__(self) -> None:
        super().__init__("datenklasse", message="Eine niedrigere Datenklasse kann nur ein Admin festlegen. Stelle dafür in den "
                         "Einstellungen des Projekts oder Zugangs einen Antrag; Neues legst du zuerst mit „intern“ an.")


# ---------------------------------------------------------------------------------------------------------------------
# Vergleichen


def klasse(art: str, obj: dict | None, cfg: dict | None) -> str:
    """Wirksame Klasse; für einen Eintrag, den es noch nicht gibt, die Klasse ohne Angabe."""
    if not obj:
        return DK.OHNE_KLASSE
    return DK.projekt_klasse(obj) if art == PROJEKT else DK.zugang_klasse(obj, cfg)


def lockert(alt: str, neu: str) -> bool:
    return not DK.mindestens(neu, DK.normal(alt))


def _anderer_server(alt: dict, neu: dict) -> bool:
    return alt.get("type") != neu.get("type") or bool(set(C.hosts(neu)) - set(C.hosts(alt)))


# ---------------------------------------------------------------------------------------------------------------------
# Speichern


def anwenden(cfg: dict | None, art: str, alt: dict | None, neu: dict, darf_lockern: bool) -> tuple[str, str] | None:
    """Vor dem Speichern: ``neu`` prüfen und bei Bedarf anpassen. Wirft ``NurAdmin`` bei einer unerlaubten Lockerung.

    Gibt (vorher, nachher) zurück, wenn sich bei aktiver Policy die wirksame Klasse ändert – für das Protokoll."""
    alt = alt if (alt or {}).get("id") else None
    if art == ZUGANG and neu.get("connector_id"):
        neu.pop(FELD, None)  # Klasse kommt vom Konnektor
        return None
    vorher, nachher = klasse(art, alt, cfg), klasse(art, neu, cfg)
    umgezogen = art == ZUGANG and alt is not None and _anderer_server(alt, neu)
    if DK.policy_aktiv(cfg) and not darf_lockern:
        if lockert(vorher, nachher):
            raise NurAdmin
        if umgezogen and lockert(DK.OHNE_KLASSE, nachher):
            # Genehmigt war dieser Zugang zu einem anderen Server: am neuen beginnt er wieder wie ein neuer
            neu[DK.FELD] = nachher = DK.OHNE_KLASSE
    if vorher != nachher or umgezogen:
        neu.pop(FELD, None)
    if vorher == nachher or not DK.policy_aktiv(cfg):
        return None
    return vorher, nachher


def neu_ohne_lockerung(cfg: dict | None, obj: dict, alt_klasse: str = DK.OHNE_KLASSE, darf_lockern: bool = False) -> None:
    """Für Wege, auf denen die Person keine Klasse wählt (Kopie, Import): nie lockerer als ``alt_klasse`` und ``intern``."""
    if DK.policy_aktiv(cfg) and not darf_lockern:
        obj[DK.FELD] = DK.hoechste([obj.get(DK.FELD), alt_klasse, DK.OHNE_KLASSE])


# ---------------------------------------------------------------------------------------------------------------------
# Antrag


def stellen(cfg: dict | None, art: str, obj: dict, nach: Any, grund: Any, antrag_id: str, ts: float) -> dict:
    """Antrag am Eintrag ablegen. Ein früherer Antrag wird ersetzt."""
    if not DK.policy_aktiv(cfg):
        raise ValueError("Die Gruppen-Policy ist aus. Die Datenklasse lässt sich direkt ändern.")
    if art == ZUGANG and obj.get("connector_id"):
        raise ValueError("Die Datenklasse dieses Zugangs kommt vom Konnektor. Nur der Admin ändert sie dort.")
    ziel, von = DK.clean(nach, pflicht=True), klasse(art, obj, cfg)
    if not lockert(von, ziel):
        raise ValueError("Dafür braucht es keinen Antrag: Gleich oder strenger kannst du selbst einstellen.")
    text = " ".join(str(grund or "").split())
    if len(text) < GRUND_MIN:
        raise ValueError("Bitte kurz begründen, warum die niedrigere Datenklasse passt.")
    if len(text) > GRUND_MAX:
        raise ValueError(f"Die Begründung ist zu lang (höchstens {GRUND_MAX} Zeichen).")
    obj[FELD] = {"id": antrag_id, "von": von, "nach": ziel, "grund": text, "am": ts, "stand": OFFEN}
    return obj[FELD]


def offene(cfg: dict | None, personen: Iterable[tuple[str, dict]]) -> list[dict]:
    """Offene Anträge für den Admin, älteste zuerst. ``personen``: (Benutzer-ID, Daten der Person). Nur Name, Klassen und
    Begründung, keine Inhalte und keine Felder des Zugangs. Ohne aktive Policy leer."""
    if not DK.policy_aktiv(cfg):
        return []
    out = []
    for uid, meta in personen:
        for art in ARTEN:
            for obj in (meta.get(SAMMLUNG[art]) or {}).values():
                a = obj.get(FELD)
                if isinstance(a, dict) and a.get("stand") == OFFEN:
                    out.append({"person": uid, "art": art, "objekt": obj.get("id"), "name": obj.get("name") or "",
                                **{k: a.get(k) for k in ("id", "von", "nach", "grund", "am")}})
    return sorted(out, key=lambda x: x["am"] or 0)


def entscheiden(cfg: dict | None, art: str, obj: dict | None, antrag_id: str, genehmigt: bool, admin: str, ts: float) -> dict:
    """Antrag genehmigen (setzt die Klasse) oder ablehnen. Nur genau der Antrag, den der Admin gesehen hat."""
    if not DK.policy_aktiv(cfg):
        raise ValueError("Die Gruppen-Policy ist aus. Anträge auf eine niedrigere Datenklasse ruhen so lange.")
    a = (obj or {}).get(FELD)
    if not isinstance(a, dict) or a.get("id") != antrag_id or a.get("stand") != OFFEN or klasse(art, obj, cfg) != a.get("von"):
        raise CR.Conflict("datenklasse", message="Diesen Antrag gibt es so nicht mehr. Die Liste ist neu geladen.")
    if genehmigt:
        obj[DK.FELD] = a["nach"]
    obj[FELD] = {**a, "stand": GENEHMIGT if genehmigt else ABGELEHNT, "entschieden_am": ts, "entschieden_von": admin}
    return obj[FELD]


# ---------------------------------------------------------------------------------------------------------------------
# Zugriffsprotokoll


def protokoll(art: str, obj: dict, von: str, nach: str) -> dict:
    """Ziel eines Eintrags: Art, Name und Klassen. Nie die Begründung."""
    ende = f": {DK.label(von)} → {DK.label(nach)}"
    name = " ".join(str(obj.get("name") or "").split())[:60]
    return {"object": f"{_NAMEN[art]} {name}{ende}"}
