"""Datenklasse an Konnektor, Zugang, Projekt und Aufgabe (KI-Strategie P0.3, ADR-0024) – HA-frei.

Drei Klassen, aufsteigend: ``oeffentlich`` < ``intern`` < ``vertraulich`` (angezeigt als „vertraulich+“), dazu das
Merkmal ``personenbezogen`` (ja/nein). Woher die Klasse kommt:

- **Konnektor:** der Admin legt sie fest (Admin-Konfiguration, ``connectors.clean``). Pflicht beim Anlegen, sobald die
  Gruppen-Policy aktiv ist (ADR-0023: ohne Policy ändert sich nichts).
- **Zugang aus einem Konnektor:** erbt Klasse und Merkmal des Konnektors; eine eigene Angabe am Zugang zählt nicht.
- **Eigener Zugang der Person:** Klasse und Merkmal wählbar (``manage.build_credential``).
- **Projekt:** eigene Klasse; neue Projekte beginnen mit ``NEUES_PROJEKT`` (``intern``).
- **Aufgabe:** erbt die Klasse ihres Projekts.

Was keine Klasse trägt (Bestand vor P0.3, Projekte aus anderen Wegen), bekommt ``OHNE_KLASSE`` – **beim Lesen**, nicht
durch Umschreiben der gespeicherten Daten. So steht die Regel für den Bestand an genau einer Stelle und lässt sich
ändern, ohne Daten umzustellen. Ein unbekannter Wert gilt als die höchste Klasse (fail closed).

Die Klasse wirkt hier noch nicht auf die Modellwahl; das Gate kommt mit P0.4 (``datalock.py`` über
``governance.vor_modell``).
"""
from __future__ import annotations

from typing import Any, Iterable

OEFFENTLICH = "oeffentlich"
INTERN = "intern"
VERTRAULICH = "vertraulich"
KLASSEN = (OEFFENTLICH, INTERN, VERTRAULICH)          # aufsteigend
_RANG = {k: i for i, k in enumerate(KLASSEN)}
LABELS = {OEFFENTLICH: "öffentlich", INTERN: "intern", VERTRAULICH: "vertraulich+"}

# ANNAHME (Frage 10 / ADR-0023 Punkt 3, noch nicht abgestimmt): Was keine Klasse hat, gilt als „intern“.
# Das ist die einzige Stelle für diese Regel – ändert die Abstimmung sie, nur hier anpassen.
OHNE_KLASSE = INTERN

# Entschieden (ADR-0024 Punkt 2): neue Projekte beginnen mit „intern“.
NEUES_PROJEKT = INTERN

# Felder am Konnektor, Zugang und Projekt
FELD = "datenklasse"
FELD_PB = "personenbezogen"

# Unterschlüssel der Gruppen-Policy in der Admin-Konfiguration (``governance`` → ``gruppenpolicy`` → ``aktiv``).
# ANNAHME bis P0.21 (#9): Name und Ort des Hauptschalters; dort wird er festgelegt.
_POLICY = "gruppenpolicy"


def label(klasse: str) -> str:
    return LABELS.get(klasse, klasse)


def normal(wert: Any) -> str:
    """Gespeicherten Wert in eine Klasse übersetzen: leer → ``OHNE_KLASSE``, unbekannt → höchste Klasse (fail closed)."""
    if wert is None or wert == "":
        return OHNE_KLASSE
    v = str(wert).strip().casefold()
    v = {"öffentlich": OEFFENTLICH, "vertraulich+": VERTRAULICH}.get(v, v)
    return v if v in _RANG else KLASSEN[-1]


def clean(wert: Any, pflicht: bool = False, was: str = "") -> str | None:
    """Eingabe aus Formular oder Admin-Konfiguration prüfen. Leer ist ``None`` (nicht festgelegt), außer bei Pflicht."""
    if wert is None or str(wert).strip() == "":
        if pflicht:
            raise ValueError(f"{was + ': ' if was else ''}Bitte eine Datenklasse wählen "
                             f"({', '.join(LABELS.values())}).")
        return None
    v = str(wert).strip().casefold()
    v = {"öffentlich": OEFFENTLICH, "vertraulich+": VERTRAULICH}.get(v, v)
    if v not in _RANG:
        raise ValueError(f"{was + ': ' if was else ''}unbekannte Datenklasse „{str(wert)[:40]}“ "
                         f"(möglich: {', '.join(LABELS.values())}).")
    return v


def hoechste(klassen: Iterable[Any]) -> str | None:
    """Höchste Klasse einer Liste (leere Einträge zählen als ``OHNE_KLASSE``). Leere Liste: ``None``."""
    werte = [normal(k) for k in klassen]
    return max(werte, key=_RANG.__getitem__) if werte else None


def mindestens(klasse: Any, grenze: str) -> bool:
    """Ist ``klasse`` gleich oder höher als ``grenze``? (z. B. ``mindestens(k, INTERN)`` für das Gate in P0.4)"""
    return _RANG[normal(klasse)] >= _RANG[grenze]


# ------------------------------------------------------------------ Gruppen-Policy (ADR-0023)

def policy_aktiv(cfg: dict | None) -> bool:
    """Gilt die Gruppen-Policy? Bis P0.21 ein Eintrag in der Admin-Konfiguration, Standard aus."""
    from . import governance as GV

    return GV.einstellungen(cfg, _POLICY).get("aktiv") is True


# ------------------------------------------------------------------ Konnektor

def konnektor_felder(raw: dict, alt: dict | None, pflicht: bool, name: str = "") -> dict:
    """Datenklasse und Merkmal für die gespeicherte Fassung eines Konnektors (``connectors.clean``).

    ``pflicht`` gilt nur für neue Konnektoren (``alt`` ist None). Bestehende ohne Klasse bleiben ohne (Bestand,
    ``OHNE_KLASSE``); eine einmal gesetzte Klasse lässt sich nicht wieder leeren, solange die Pflicht gilt."""
    klasse = clean(raw.get(FELD), pflicht=pflicht and (alt is None or bool((alt or {}).get(FELD))), was=f"„{name}“")
    out: dict[str, Any] = {FELD: klasse}
    out[FELD_PB] = bool(raw.get(FELD_PB)) if FELD_PB in raw else bool((alt or {}).get(FELD_PB))
    return out


def konnektor_klasse(k: dict | None) -> str:
    return normal((k or {}).get(FELD))


# ------------------------------------------------------------------ Zugang

def zugang_felder(raw: dict, alt: dict | None) -> dict:
    """Klasse und Merkmal eines eigenen Zugangs (``manage.build_credential``). Nicht genannt: wie bisher."""
    alt = alt or {}
    if alt.get("connector_id"):
        # Zugang eines Konnektors: Klasse und Merkmal kommen vom Konnektor, nur der Admin ändert sie dort
        return {FELD: None, FELD_PB: False}
    klasse = clean(raw[FELD], was="Zugang") if FELD in raw else alt.get(FELD)
    pb = bool(raw[FELD_PB]) if FELD_PB in raw else bool(alt.get(FELD_PB))
    return {FELD: klasse, FELD_PB: pb}


def _konnektor(cred: dict, cfg: dict | None) -> dict | None:
    cid = cred.get("connector_id")
    if not cid:
        return None
    return next((k for k in (cfg or {}).get("connectors") or [] if k.get("id") == cid), {})


def zugang_klasse(cred: dict, cfg: dict | None) -> str:
    """Klasse eines Zugangs: aus dem Konnektor geerbt, sonst die eigene, sonst ``OHNE_KLASSE``.

    Ein Zugang, dessen Konnektor es nicht mehr gibt, ist ohnehin gesperrt (``connectors.locked``); er bekommt
    ``OHNE_KLASSE``, nicht seine eigene Angabe."""
    k = _konnektor(cred, cfg)
    if k is not None:
        return konnektor_klasse(k)
    return normal(cred.get(FELD))


def zugang_personenbezogen(cred: dict, cfg: dict | None) -> bool:
    k = _konnektor(cred, cfg)
    return bool((k if k is not None else cred).get(FELD_PB))


def zugang_geerbt(cred: dict) -> bool:
    """Kommt die Klasse vom Konnektor (in der Oberfläche nicht änderbar)?"""
    return bool(cred.get("connector_id"))


def zugang_ansicht(cred: dict, cfg: dict | None) -> dict:
    """Felder für die Oberfläche: wirksame Klasse, Merkmal, ob geerbt und ob festgelegt."""
    k = _konnektor(cred, cfg)
    quelle = k if k is not None else cred
    return {"datenklasse_wirksam": zugang_klasse(cred, cfg), "personenbezogen_wirksam": zugang_personenbezogen(cred, cfg),
            "datenklasse_geerbt": k is not None, "datenklasse_gesetzt": bool(quelle.get(FELD))}


# ------------------------------------------------------------------ Projekt und Aufgabe

def projekt_felder(raw: dict, alt: dict | None) -> dict:
    """Klasse eines Projekts beim Speichern. Neue Projekte ohne Angabe: ``NEUES_PROJEKT``; bestehende ohne Angabe
    behalten ihren Wert (auch „nicht festgelegt“ beim Bestand)."""
    neu = not (alt or {}).get("id")
    if FELD in raw:
        klasse = clean(raw[FELD], was="Projekt")
        if klasse is None and neu:
            klasse = NEUES_PROJEKT
        elif klasse is None and (alt or {}).get(FELD):
            raise ValueError("Projekt: Die Datenklasse lässt sich ändern, aber nicht entfernen.")
        return {FELD: klasse}
    return {FELD: NEUES_PROJEKT if neu else (alt or {}).get(FELD)}


def projekt_klasse(projekt: dict | None) -> str:
    return normal((projekt or {}).get(FELD))


def aufgabe_klasse(aufgabe: dict, projekte: dict) -> str:
    """Klasse einer geplanten Aufgabe: die ihres Projekts; ohne (vorhandenes) Projekt ``OHNE_KLASSE``."""
    p = projekte.get(aufgabe.get("project_id") or "")
    return projekt_klasse(p) if p else OHNE_KLASSE


def uebersicht(meta: dict, cfg: dict | None) -> dict:
    """Wie viele Projekte und Zugänge einer Person welche Klasse haben, und wie viele davon nur über ``OHNE_KLASSE``
    (für die Admin-Übersicht beim Einschalten der Policy, ADR-0023)."""
    out: dict[str, Any] = {"projekte": dict.fromkeys(KLASSEN, 0), "zugaenge": dict.fromkeys(KLASSEN, 0),
                           "ohne_klasse": {"projekte": 0, "zugaenge": 0}}
    for p in (meta.get("projects") or {}).values():
        out["projekte"][projekt_klasse(p)] += 1
        out["ohne_klasse"]["projekte"] += 0 if p.get(FELD) else 1
    for c in (meta.get("credentials") or {}).values():
        out["zugaenge"][zugang_klasse(c, cfg)] += 1
        k = _konnektor(c, cfg)
        out["ohne_klasse"]["zugaenge"] += 0 if (k if k is not None else c).get(FELD) else 1
    return out
