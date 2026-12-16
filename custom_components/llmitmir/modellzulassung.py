"""Modellklasse von Hand und Zulassungsliste (KI-Strategie P0.2) – HA-frei.

Für jedes Modell legt der Admin fest, ob es lokal gehostet wird oder extern läuft. Geraten wird nichts: Was der Admin
nicht festgelegt hat, ist bei eingeschalteter Zulassungsliste ``unklar``, und ``unklar`` gilt wie ``extern``.

**Modellklasse** (``klasse``):
- ``lokal``: läuft im eigenen bzw. im Rechenzentrum des Hauptanbieters.
- ``extern``: läuft bei einem Dritten (kostenpflichtige externe Anbieter, vom Hauptanbieter weitergeleitete Modelle).
- ``unklar``: nicht festgelegt oder nicht bekannt. Gilt wie ``extern``.

Die strengere Angabe gewinnt: Meldet der Anbieter ein Modell als extern (kostenpflichtiger externer Anbieter oder vom
Hauptanbieter als extern markiert), bleibt es extern, auch wenn der Admin ``lokal`` eingetragen hat. Die Admin-Ansicht
zeigt dann einen Hinweis. Eine vom Admin gesetzte Klasse gilt auch bei ausgeschalteter Zulassungsliste. Sie kann ein
Modell dort nur strenger machen als heute, weil ohne Eintrag das bisherige Verhalten gilt.

**Zulassungsliste** (``aktiv``): Eingeschaltet sind nur Modelle wählbar, die der Admin zugelassen hat. Neue Modelle
erscheinen als „nicht zugelassen“. Zur Freigabe gehören Klasse, Herkunft, Lizenz, Hosting-Ort und ein Link zur
Modellkarte. Ausgeschaltet (Standard) verhält sich LLMitMir wie bisher: Alle Modelle sind zugelassen, und ohne Eintrag
gilt die Angabe des Anbieters.

Annahme bis zur Entscheidung in P0.0 (#2): Die Liste ist ein eigener Admin-Schalter, Standard aus. Sobald es die
Gruppen-Policy gibt (P0.21), kann sie den Schalter vorgeben.

Gespeichert unter ``governance`` → ``modellzulassung`` in der Admin-Konfiguration::

    {"aktiv": False,
     "modelle": {"<modellschlüssel>": {"klasse": "lokal", "zugelassen": True, "herkunft": "…", "lizenz": "…",
                                       "hosting": "…", "modellkarte": "https://…", "geaendert": 1765720000.0,
                                       "von": "<HA-Benutzer-ID>"}}}
"""
from __future__ import annotations

import re
from typing import Any

from .const import GOVERNANCE_KEY

PAKET = "modellzulassung"

LOKAL = "lokal"
EXTERN = "extern"
UNKLAR = "unklar"
KLASSEN = (LOKAL, EXTERN, UNKLAR)

TEXTFELDER = ("herkunft", "lizenz", "hosting")
PFLICHT_FREIGABE = ("herkunft", "hosting")   # ohne diese Angaben keine Zulassung (Annahme, siehe ENTWICKLUNG.md)
TEXT_MAX = 200
URL_MAX = 500
KEY_MAX = 300
MAX_MODELLE = 1000
_URL = re.compile(r"^https?://\S+$", re.I)


def _text(v: Any, n: int = TEXT_MAX) -> str:
    return " ".join(str(v or "").split())[:n]


def _url(v: Any) -> str:
    u = str(v or "").strip()
    return u if u and len(u) <= URL_MAX and _URL.match(u) else ""


def _eintrag(v: Any) -> dict | None:
    if not isinstance(v, dict):
        return None
    out: dict = {"klasse": v.get("klasse") if v.get("klasse") in KLASSEN else None,
                 "zugelassen": v.get("zugelassen") is True}
    for f in TEXTFELDER:
        out[f] = _text(v.get(f))
    out["modellkarte"] = _url(v.get("modellkarte"))
    try:
        out["geaendert"] = round(float(v.get("geaendert") or 0), 1)
    except (TypeError, ValueError):
        out["geaendert"] = 0.0
    out["von"] = _text(v.get("von"), 64)
    if out["zugelassen"] and out["klasse"] is None:  # Zulassung ohne Klasse gibt es nicht (gespeicherte Altlast)
        out["zugelassen"] = False
    return out


def clean(v: Any) -> dict:
    """Gespeicherte Einstellungen bereinigen: unbekannte Felder weg, Klasse nur aus ``KLASSEN``, Texte gekürzt."""
    v = v if isinstance(v, dict) else {}
    modelle: dict[str, dict] = {}
    for k, e in (v.get("modelle") or {}).items() if isinstance(v.get("modelle"), dict) else ():
        key = str(k or "").strip()[:KEY_MAX]
        x = _eintrag(e)
        if key and x is not None and len(modelle) < MAX_MODELLE:
            modelle[key] = x
    return {"aktiv": v.get("aktiv") is True, "modelle": modelle}


def einstellungen(cfg: dict | None) -> dict:
    """Die bereinigten Einstellungen aus der Admin-Konfiguration (fehlt etwas: Standard, Liste aus)."""
    g = (cfg or {}).get(GOVERNANCE_KEY)
    return clean(g.get(PAKET) if isinstance(g, dict) else None)


def _roh(cfg: dict | None) -> dict:
    """Ohne Bereinigung lesen (schnell, für Aufrufe in jedem Lauf). Fehlerhafte Werte gelten wie „nicht gesetzt“."""
    g = (cfg or {}).get(GOVERNANCE_KEY)
    v = g.get(PAKET) if isinstance(g, dict) else None
    return v if isinstance(v, dict) else {}


def aktiv(cfg: dict | None) -> bool:
    return _roh(cfg).get("aktiv") is True


def eintrag(cfg: dict | None, key: str) -> dict | None:
    m = _roh(cfg).get("modelle")
    e = m.get(key or "") if isinstance(m, dict) else None
    return _eintrag(e)


def gesetzte_klasse(cfg: dict | None, key: str) -> str | None:
    e = eintrag(cfg, key)
    return e["klasse"] if e else None


def klasse(cfg: dict | None, key: str, anbieter_extern: bool) -> str:
    """Wirksame Modellklasse. ``anbieter_extern``: Der Anbieter selbst meldet das Modell als extern (kostenpflichtiger
    externer Anbieter oder vom Hauptanbieter als extern markiert)."""
    gesetzt = gesetzte_klasse(cfg, key)
    if anbieter_extern:
        return UNKLAR if gesetzt == UNKLAR else EXTERN
    if gesetzt:
        return gesetzt
    return UNKLAR if aktiv(cfg) else LOKAL


def gilt_extern(k: str) -> bool:
    """``unklar`` gilt wie ``extern``; alles außer ``lokal`` ist extern."""
    return k != LOKAL


def zugelassen(cfg: dict | None, key: str) -> bool:
    """Darf das Modell gewählt werden? Liste aus: immer. Liste an: nur nach Freigabe durch den Admin."""
    if not aktiv(cfg):
        return True
    e = eintrag(cfg, key)
    return bool(e and e["zugelassen"])


def grund(key: str) -> str:
    return f"Das Modell „{key}“ ist nicht zugelassen. Ein Admin muss es zuerst freigeben."


def setzen(gespeichert: Any, key: str, werte: dict, anbieter_billed: bool, wer: str, jetzt: float) -> dict:
    """Neue Einstellungen mit geändertem Eintrag für ``key`` (wirft ValueError mit verständlichem Grund).

    ``werte``: klasse, zugelassen, herkunft, lizenz, hosting, modellkarte (fehlende Felder bleiben, wie sie waren).
    ``anbieter_billed``: Modell eines kostenpflichtigen externen Anbieters – kann nicht ``lokal`` sein."""
    key = str(key or "").strip()
    if not key or len(key) > KEY_MAX:
        raise ValueError("Unbekanntes Modell")
    neu = clean(gespeichert)
    alt = neu["modelle"].get(key) or _eintrag({})
    e = dict(alt)
    if "klasse" in werte:
        if werte["klasse"] not in KLASSEN:
            raise ValueError(f"Modellklasse muss {', '.join(KLASSEN)} sein")
        e["klasse"] = werte["klasse"]
    for f in TEXTFELDER:
        if f in werte:
            e[f] = _text(werte[f])
    if "modellkarte" in werte:
        url = str(werte["modellkarte"] or "").strip()
        if url and not _url(url):
            raise ValueError("Der Link zur Modellkarte muss mit http:// oder https:// beginnen")
        e["modellkarte"] = _url(url)
    if "zugelassen" in werte:
        e["zugelassen"] = werte["zugelassen"] is True
    if anbieter_billed and e["klasse"] == LOKAL:
        raise ValueError("Modelle eines kostenpflichtigen externen Anbieters laufen nie lokal")
    if e["zugelassen"]:
        if e["klasse"] is None:
            raise ValueError("Vor der Zulassung die Modellklasse festlegen (lokal, extern oder unklar)")
        fehlt = [f for f in PFLICHT_FREIGABE if not e[f]]
        if fehlt:
            raise ValueError("Für die Zulassung fehlen: " + ", ".join(_FELDNAME[f] for f in fehlt))
    if key not in neu["modelle"] and len(neu["modelle"]) >= MAX_MODELLE:
        raise ValueError("Zu viele Einträge in der Zulassungsliste")
    e["geaendert"] = round(float(jetzt), 1)
    e["von"] = _text(wer, 64)
    neu["modelle"][key] = e
    return neu


_FELDNAME = {"herkunft": "Herkunft", "lizenz": "Lizenz", "hosting": "Hosting-Ort", "modellkarte": "Modellkarte"}


def schalten(gespeichert: Any, an: bool, katalog: list[dict]) -> dict:
    """Liste ein- oder ausschalten. Einschalten nur, wenn mindestens ein angebotenes Modell zugelassen ist – sonst
    wäre kein Modell mehr wählbar."""
    neu = clean(gespeichert)
    if an:
        angeboten = {m.get("key") for m in katalog or []}
        if not any(e["zugelassen"] for k, e in neu["modelle"].items() if k in angeboten):
            raise ValueError("Vor dem Einschalten mindestens ein angebotenes Modell zulassen")
    neu["aktiv"] = bool(an)
    return neu


def ansicht(cfg: dict | None, katalog: list[dict]) -> dict:
    """Admin-Ansicht: alle angebotenen Modelle (``modelgroups.catalog``: key, name, external, billed) und Einträge zu
    Modellen, die gerade nicht angeboten werden. Neue Modelle ohne Eintrag stehen als nicht zugelassen da."""
    s = einstellungen(cfg)
    an = s["aktiv"]
    out = []
    gesehen = set()
    for m in katalog or []:
        key = m.get("key")
        if not key or key in gesehen:
            continue
        gesehen.add(key)
        out.append(_zeile(cfg, s, key, m.get("name") or key, bool(m.get("external")), bool(m.get("billed")), True))
    for key in s["modelle"]:
        if key not in gesehen:
            out.append(_zeile(cfg, s, key, key, False, False, False))
    return {"aktiv": an, "modelle": out, "klassen": list(KLASSEN), "pflicht": list(PFLICHT_FREIGABE)}


def _zeile(cfg: dict | None, s: dict, key: str, name: str, ext: bool, billed: bool, angeboten: bool) -> dict:
    e = s["modelle"].get(key)
    wirksam = klasse(cfg, key, ext or billed)
    hinweis = ""
    if e and e["klasse"] == LOKAL and (ext or billed):
        hinweis = "Der Anbieter meldet dieses Modell als extern. Es gilt als extern."
    return {"key": key, "name": name, "anbieter_extern": ext or billed, "billed": billed, "angeboten": angeboten,
            "eingetragen": e is not None, "klasse": e["klasse"] if e else None, "wirksam": wirksam,
            "extern": gilt_extern(wirksam), "zugelassen": zugelassen(cfg, key),
            "freigegeben": bool(e and e["zugelassen"]),
            **{f: (e[f] if e else "") for f in (*TEXTFELDER, "modellkarte")},
            "geaendert": e["geaendert"] if e else 0.0, "von": e["von"] if e else "", "hinweis": hinweis}


def entfernen(gespeichert: Any, key: str, katalog: list[dict]) -> dict:
    """Eintrag zu ``key`` löschen: Das Modell ist danach wieder „nicht festgelegt“ (Liste aus: Angabe des Anbieters,
    Liste an: ``unklar`` und nicht zugelassen). Wirft ValueError, wenn sonst bei eingeschalteter Liste kein angebotenes
    Modell mehr zugelassen wäre."""
    key = str(key or "").strip()
    neu = clean(gespeichert)
    if key not in neu["modelle"]:
        raise ValueError("Für dieses Modell gibt es keinen Eintrag")
    del neu["modelle"][key]
    if neu["aktiv"]:
        angeboten = {m.get("key") for m in katalog or []}
        if not any(e["zugelassen"] for k, e in neu["modelle"].items() if k in angeboten):
            raise ValueError("Das ist das letzte zugelassene Modell. Erst ein anderes zulassen oder die Liste ausschalten")
    return neu
