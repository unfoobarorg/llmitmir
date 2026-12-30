"""Gruppen-Policy pflegen: Ansichten, Prüfungen und Rückfragen (KI-Strategie P0.22, HA-frei).

``gruppenpolicy.py`` rechnet, dieses Modul bereitet die Pflege durch Admins vor; die WS-Befehle
``governance/gruppenpolicy/*`` in ``ws_governance.py`` rufen es auf:

- ``ansicht``       Stand für die Admin-Ansicht (``frontend/src/policyadmin.ts``)
- ``speichern``     eine Policy setzen oder entfernen; Ziel ist ``standard`` oder ``einheit:<id>``
- ``schalten``      Hauptschalter (ADR-0023)
- ``rueckfragen``   was eine Bestätigung braucht (ADR-0007: Löschen, Schutz lockern)
- ``folgen``        was das Einschalten auslöst, mit Zahlen statt Namen
- ``meine``         welche Vorgaben für eine Person gelten (nur lesend)

**Ehrlich anzeigen, was wirkt:** Die Felder der Policy werden gespeichert und berechnet; durchsetzen müssen sie die
jeweiligen Pakete. ``DURCHGESETZT`` nennt die Felder, bei denen das schon so ist. Wer ein Feld durchsetzt, trägt es
hier ein – sonst zeigt die Oberfläche weiter „noch ohne Wirkung“ (ein Test erinnert daran).
"""
from __future__ import annotations

from typing import Any, Iterable

from . import datenklasse as DK
from . import gruppenpolicy as GP
from . import modellgate as KG
from . import org as ORG
from . import quellenklasse as QK
from . import rechte as RE
from .const import GOVERNANCE_KEY

# Felder, die schon durchgesetzt werden. Heute keins: Der Hauptschalter bewirkt die Sperre ohne Rechte-Rolle „Erweitert“
# (rechte.py), lokale Modelle ab „intern“ (modellgate.py), die Freigabe neuer Modelle (modellfreigabe.py) und die Pflicht zur Datenklasse an neuen Konnektoren
# (datenklasse.py), aber noch keine Grenze der Policy.
DURCHGESETZT: frozenset[str] = frozenset()
# Rechte-Rollen, die schon etwas bewirken
ROLLEN_WIRKSAM: frozenset[str] = frozenset({RE.ERWEITERT})

NAMEN = {
    GP.MODELLE: "Erlaubte Modelle",
    GP.WERKZEUGGRUPPEN: "Erlaubte Werkzeuggruppen",
    GP.NUR_LESEN: "Nur lesen",
    GP.DOMAINS: "Erlaubte Ziel-Domains",
    GP.MAX_FREIGABE: "Längste Dauerfreigabe",
    GP.LEBENSDAUER: "Lebensdauer von Chats",
    GP.MAX_AUFRUFE: "Modellaufrufe je Chat",
}
_EINHEIT = f"{GP.Q_EINHEIT}:"
ERSETZEN = "die beschädigte Gruppen-Policy ersetzen (ihre gespeicherten Vorgaben gehen verloren)"


# ---------------------------------------------------------------------------------------------------------------------
# Lesen


def _roh(cfg: dict | None) -> Any:
    g = (cfg or {}).get(GOVERNANCE_KEY)
    return g.get(GP.PAKET) if isinstance(g, dict) else None


def beschaedigt(cfg: dict | None) -> bool:
    """Ist die gespeicherte Policy unlesbar? (``gruppenpolicy.stored`` ersetzt sie dann, ohne sie zu überschreiben.)"""
    roh = _roh(cfg)
    if roh is None or roh == {}:
        return False
    if not isinstance(roh, dict):
        return True
    try:
        GP.clean(roh)
    except ValueError:
        return True
    return False


def mit_einstellungen(cfg: dict | None, neu: dict) -> dict:
    """Eine Kopie von ``cfg`` mit neuer Gruppen-Policy (die anderen Pakete unter ``governance`` bleiben)."""
    cfg = dict(cfg or {})
    g = cfg.get(GOVERNANCE_KEY)
    cfg[GOVERNANCE_KEY] = {**(g if isinstance(g, dict) else {}), GP.PAKET: neu}
    return cfg


def gesetzt(policy: dict) -> list[str]:
    """Felder mit einer Vorgabe. Eine leere erlaubte Liste ist eine Vorgabe, leeres „nur lesen“ nicht."""
    return [f for f in GP.FELDER if (bool(policy.get(f)) if f in GP.VEREINIGT else policy.get(f) is not None)]


def _einheiten(org: dict) -> dict[str, dict]:
    return (org or {}).get("units") or {}


def ansicht(cfg: dict | None, katalog: Iterable[dict], werkzeuggruppen: dict[str, dict]) -> dict:
    """Alles für die Admin-Ansicht. ``verwaist``: gespeicherte Policies für Einheiten, die es nicht mehr gibt."""
    e = GP.einstellungen(cfg)
    org = ORG.stored((cfg or {}).get("org"))
    units = _einheiten(org)
    return {
        "aktiv": e["aktiv"], "beschaedigt": beschaedigt(cfg), "org_aktiv": bool(org.get("enabled")),
        "standard": e["standard"],
        "einheiten": [{"id": uid, "name": u.get("name") or uid, "ebene": u.get("level") or "",
                       "ueber": u.get("parent") if u.get("parent") in units else None,
                       "mitglieder": len(u.get("members") or []), "policy": e["gruppen"].get(uid)}
                      for uid, u in units.items()],
        "verwaist": [{"id": uid, "felder": gesetzt(p)} for uid, p in e["gruppen"].items() if uid not in units],
        "ausnahmen": len(e["ausnahmen"]),
        "grenzen": {f: list(g) for f, g in GP.GRENZEN.items()},
        "durchgesetzt": [f for f in GP.FELDER if f in DURCHGESETZT],
        "modelle": [{"key": m["key"], "name": m.get("name") or m["key"]} for m in katalog],
        "werkzeuggruppen": [{"id": g, "label": v.get("label") or g} for g, v in werkzeuggruppen.items()],
    }


# ---------------------------------------------------------------------------------------------------------------------
# Ändern


def einheit_von(ziel: str) -> str | None:
    """Einheit aus dem Ziel (``einheit:<id>``) oder ``None`` für die Standard-Policy."""
    if ziel == GP.Q_STANDARD:
        return None
    if ziel.startswith(_EINHEIT) and len(ziel) > len(_EINHEIT):
        return ziel[len(_EINHEIT):]
    raise ValueError("Gruppen-Policy: unbekanntes Ziel.")


def _pruefen(roh: Any) -> dict:
    """Wie ``gruppenpolicy.clean_policy``, aber mit den Namen der Oberfläche statt der Feldnamen in der Meldung."""
    if not isinstance(roh, dict):
        raise ValueError("Gruppen-Policy: ungültige Vorgaben.")
    try:
        return GP.clean_policy(roh)
    except ValueError as err:
        feld, trenner, rest = str(err).partition(":")
        raise ValueError(NAMEN.get(feld, feld) + trenner + rest) from None


def speichern(cfg: dict | None, ziel: str, policy: Any) -> dict:
    """Neue Einstellungen mit der Policy für ``ziel``; ``None`` entfernt sie (Standard: keine Vorgaben).

    Setzen geht nur für vorhandene Einheiten, entfernen auch für gelöschte. Alles andere bleibt, wie es ist."""
    uid = einheit_von(ziel)
    neu = GP.einstellungen(cfg)
    neu = {k: neu[k] for k in ("aktiv", "standard", "gruppen", "ausnahmen")}
    if uid is None:
        neu["standard"] = GP.leer() if policy is None else _pruefen(policy)
        return neu
    gruppen = dict(neu["gruppen"])
    if policy is None:
        gruppen.pop(uid, None)
    elif uid not in _einheiten(ORG.stored((cfg or {}).get("org"))):
        raise ValueError("Diese Einheit gibt es nicht mehr – eine Policy lässt sich nur noch entfernen.")
    else:
        gruppen[uid] = _pruefen(policy)
    neu["gruppen"] = gruppen
    return neu


def schalten(cfg: dict | None, aktiv: bool) -> dict:
    e = GP.einstellungen(cfg)
    return {k: e[k] for k in ("standard", "gruppen", "ausnahmen")} | {"aktiv": bool(aktiv)}


def geaendert(cfg: dict | None, neu: dict) -> bool:
    return beschaedigt(cfg) or GP.stored(neu) != GP.einstellungen(cfg)


def gelockert(cfg: dict | None, neu: dict, personen: Iterable[str] = ()) -> list[str]:
    """Felder, die durch ``neu`` für irgendjemanden lockerer werden.

    Verglichen wird die **wirksame** Policy je Person: So fällt auch auf, wenn die erste Policy einer Einheit die
    strengere Standard-Policy verdrängt oder eine entfernte Policy etwas freigibt. Dazu die Policies selbst, damit eine
    Einheit ohne Mitglieder nicht unbemerkt gelockert wird. Bei ausgeschalteter Policy gilt nichts, also lockert nichts."""
    alt = GP.einstellungen(cfg)
    if not alt["aktiv"]:
        return []
    neu_cfg = mit_einstellungen(cfg, neu)
    out: set[str] = set(GP.lockerungen(alt["standard"], neu["standard"]))
    for uid, p in alt["gruppen"].items():
        if uid in neu["gruppen"]:
            out.update(GP.lockerungen(p, neu["gruppen"][uid]))
    for person in {*personen, *ORG.people(ORG.stored((cfg or {}).get("org")))}:
        out.update(GP.lockerungen(GP.wirksam(cfg, person).policy, GP.wirksam(neu_cfg, person).policy))
    return [f for f in GP.FELDER if f in out]


def rueckfragen(cfg: dict | None, ziel: str, neu: dict, personen: Iterable[str] = ()) -> list[str]:
    """Was beim Speichern einer Policy eine Bestätigung braucht (ADR-0007). Leer: normale Änderung."""
    out: list[str] = []
    if beschaedigt(cfg):
        out.append(ERSETZEN)
    uid = einheit_von(ziel)
    if uid is not None and uid in GP.einstellungen(cfg)["gruppen"] and uid not in neu["gruppen"]:
        u = _einheiten(ORG.stored((cfg or {}).get("org"))).get(uid)
        out.append(f"die Policy von „{u['name']}“ entfernen" if u else "die Policy einer gelöschten Einheit entfernen")
    if felder := gelockert(cfg, neu, personen):
        out.append(f"Vorgaben lockern ({', '.join(NAMEN[f] for f in felder)})")
    return out


# ---------------------------------------------------------------------------------------------------------------------
# Hauptschalter


def ohne_klasse(cfg: dict | None, metas: Iterable[dict]) -> dict[str, int]:
    """Wie viele Konnektoren, eigene Zugänge und Projekte keine Datenklasse haben (Summen über alle Personen).

    Zugänge aus einem Konnektor zählen nicht einzeln: Ihre Klasse kommt vom Konnektor."""
    out = {"konnektoren": sum(1 for k in (cfg or {}).get("connectors") or [] if not k.get(DK.FELD)),
           "zugaenge": 0, "projekte": 0}
    for meta in metas:
        out["zugaenge"] += sum(1 for c in (meta.get("credentials") or {}).values()
                               if not c.get("connector_id") and not c.get(DK.FELD))
        out["projekte"] += sum(1 for p in (meta.get("projects") or {}).values() if not p.get(DK.FELD))
    return out


SPRACHE_FEHLT = "Für die Spracherkennung ist kein Modell eingetragen. Spracheingabe geht danach nicht, auch nicht über den Browser"
SPRACHE_GESPERRT = "Das Modell für die Spracherkennung ist nicht freigegeben. Spracheingabe geht danach nicht"
SPRACHE_EXTERN = "Die Spracherkennung läuft extern. In Chats mit internen Daten geht danach keine Spracheingabe"


def folgen(cfg: dict | None, personen: Iterable[str], admin: str, bestand: dict[str, int],
           ohne_lokales: int = 0, gesperrt: int = 0, modelle: int = 0, sprache: str = "") -> list[str]:
    """Was das Einschalten auslöst – für die Rückfrage. ``personen``: alle mit Zugriff auf LLMitMir. Keine Namen.
    ``ohne_lokales``: wie viele von ihnen kein lokales Modell wählen können (Warnung, steht deshalb weit oben).
    ``gesperrt`` von ``modelle``: angebotene Modelle ohne Freigabe (modellfreigabe.py). ``sprache``: einer der Sätze
    ``SPRACHE_*``. Ganz ohne freigegebenes Chatmodell kommt es nicht bis hierher."""
    alle = list(dict.fromkeys(personen))
    ohne = [p for p in alle if RE.ERWEITERT not in RE.rollen(cfg, p)]
    out = []
    if beschaedigt(cfg):
        out.append("Die gespeicherte Gruppen-Policy ist beschädigt und wird durch eine leere ersetzt")
    if alle and ohne_lokales >= len(alle):
        out.append("Achtung: Es gibt kein freigegebenes lokales Modell. Chats mit internen Daten bekommen dann keine Antwort mehr")
    elif ohne_lokales:
        out.append(f"Achtung: {ohne_lokales} von {len(alle)} Personen haben kein nutzbares lokales Modell. Ihre Chats mit internen "
                   "Daten bekommen dann keine Antwort mehr")
    if gesperrt:
        out.append(f"Nicht freigegeben sind {gesperrt} von {modelle} Modellen. Sie sind danach für alle gesperrt")
    if sprache:
        out.append(sprache)
    out.append("Neue Modelle bleiben gesperrt, bis ein Admin sie einstuft und freigibt")
    out.append(f"Ab der Datenklasse „{DK.label(KG.GRENZE)}“ antworten nur noch lokale Modelle, externe werden abgelehnt")
    out.append(f"Projekte, Zugänge und Konnektoren ohne Datenklasse gelten als „{DK.label(DK.OHNE_KLASSE)}“")
    out.append("Daten aus Home Assistant, von Seiten im eigenen Netz und aus Kacheln ohne Projekt gelten als „intern“")
    if locker := QK.gelockert(cfg):
        out.append(f"Davon hat ein Admin {len(locker)} für alle gelockert")
    out.append("Eine niedrigere Datenklasse legt dann nur noch ein Admin fest, auf Antrag der Person")
    if any(bestand.values()):
        out.append(f"Heute ohne Datenklasse: Projekte {bestand['projekte']}, eigene Zugänge {bestand['zugaenge']}, "
                   f"Konnektoren {bestand['konnektoren']}")
    if ohne:
        out.append(f"Code-Sessions, geplante Aufgaben und Werkbank sind für {len(ohne)} von {len(alle)} Personen "
                   "gesperrt, weil ihnen die Rechte-Rolle „Erweitert“ fehlt")
    if admin in ohne:
        out.append("Das gilt auch für dich: Admins haben „Erweitert“ nicht automatisch")
    out.append("Neue Konnektoren lassen sich nur noch mit Datenklasse anlegen")
    out.append("Datenschutz und Mitbestimmung (Betriebs- bzw. Personalrat) sollten vorher geklärt sein")
    return out


AUSSCHALTEN = ["Die Vorgaben gelten dann für niemanden mehr",
               "Die Datenklasse sperrt keine externen Modelle mehr",
               "Modelle ohne Freigabe sind wieder wählbar, außer die Zulassungsliste ist selbst eingeschaltet",
               "Die Datenklasse lockert dann jede Person selbst, ohne Antrag",
               "Code-Sessions, geplante Aufgaben und Werkbank stehen wieder allen offen",
               "Gespeicherte Vorgaben, Rechte-Rollen und Datenklassen bleiben erhalten"]


# ---------------------------------------------------------------------------------------------------------------------
# Zugriffsprotokoll (``admin_action``): Ziel und Feldnamen, nie Werte


def protokoll(alt: dict, neu: dict, ziel: str) -> dict:
    uid = einheit_von(ziel)
    wer = "Standard" if uid is None else f"Einheit {uid}"
    if uid is not None and uid not in neu["gruppen"]:
        was = "entfernt"
    else:
        a = alt["standard"] if uid is None else alt["gruppen"].get(uid)
        n = neu["standard"] if uid is None else neu["gruppen"][uid]
        felder = [f for f in GP.FELDER if (a or GP.leer())[f] != n[f]]
        was = ", ".join(felder) or ("angelegt" if a is None else "gespeichert")
    return {"target": {"object": f"Gruppen-Policy: {wer}: {was}"[:120]}, "outcome": "ok"}


def protokoll_schalter(aktiv: bool) -> dict:
    return {"target": {"object": f"Gruppen-Policy: {'ein' if aktiv else 'aus'}"}, "outcome": "ok"}


# ---------------------------------------------------------------------------------------------------------------------
# Für die Person


def meine(cfg: dict | None, person: str, werkzeuggruppen: dict[str, dict]) -> dict:
    """Die Vorgaben, die für ``person`` gelten, mit Herkunft (nur lesend). Projekte und Aufgaben können strenger sein."""
    w = GP.wirksam(cfg, person)
    if not w.aktiv:
        return {"aktiv": False, "felder": []}
    units = _einheiten(ORG.stored((cfg or {}).get("org")))
    felder = []
    for f in gesetzt(w.policy):
        quellen = [units[q[len(_EINHEIT):]]["name"] if q.startswith(_EINHEIT) else None for q in w.quellen.get(f, [])]
        felder.append({"feld": f, "wert": w.policy[f], "durchgesetzt": f in DURCHGESETZT,
                       "einheiten": [q for q in quellen if q], "standard": GP.Q_STANDARD in w.quellen.get(f, [])})
    return {"aktiv": True, "felder": felder,
            "werkzeuggruppen": {g: v.get("label") or g for g, v in werkzeuggruppen.items()}}
