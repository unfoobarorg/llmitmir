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

**Zwei Wege, auf denen die Liste gilt** (``gilt``): der eigene Schalter (``aktiv``, Standard aus) und eine eingeschaltete
Gruppen-Policy (E3, ADR-0030). Die Policy ändert den Schalter nicht: Ist sie wieder aus, gilt, was dort eingestellt ist.
Was nur mit der Policy dazukommt (Meldung, Übergang, Vorschläge), steht in ``modellfreigabe.py``.

Gespeichert unter ``governance`` → ``modellzulassung`` in der Admin-Konfiguration::

    {"aktiv": False,
     "modelle": {"<modellschlüssel>": {"klasse": "lokal", "zugelassen": True, "herkunft": "…", "lizenz": "…",
                                       "hosting": "…", "modellkarte": "https://…", "geaendert": 1765720000.0,
                                       "von": "<HA-Benutzer-ID>"}},
     "gemeldet": ["<modellschlüssel>"],    # nur mit Gruppen-Policy: den Admins schon gemeldet oder vorgelegt
     "uebergang": ["<modellschlüssel>"],   # nur mit Gruppen-Policy: läuft weiter, bis ein Admin entscheidet
     "sprache": "<modellschlüssel>"}       # dasselbe für das Modell der Spracherkennung; leer: kein Übergang
"""
from __future__ import annotations

import re
from typing import Any, Iterable

from . import datenklasse as DK
from .const import GOVERNANCE_KEY

PAKET = "modellzulassung"
GEMELDET = "gemeldet"
UEBERGANG = "uebergang"
SPRACHE = "sprache"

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
    # Fehlen die Listen, bleiben sie weg: Daran erkennt modellfreigabe.koppeln, dass die Policy hier noch nie galt
    listen = {f: schluessel(v[f]) for f in (GEMELDET, UEBERGANG) if isinstance(v.get(f), list)}
    if isinstance(v.get(SPRACHE), str):
        listen[SPRACHE] = v[SPRACHE].strip()[:KEY_MAX]
    return {"aktiv": v.get("aktiv") is True, "modelle": modelle, **listen}


def schluessel(werte: list) -> list[str]:
    """Modellschlüssel ohne Doppelte; sind es zu viele, fallen die ältesten weg."""
    return list(dict.fromkeys(k for k in (str(x or "").strip()[:KEY_MAX] for x in werte) if k))[-MAX_MODELLE:]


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


def gilt(cfg: dict | None) -> bool:
    """Sind nur zugelassene Modelle nutzbar? Eigener Schalter oder eingeschaltete Gruppen-Policy (ADR-0030)."""
    return aktiv(cfg) or DK.policy_aktiv(cfg)


def im_uebergang(cfg: dict | None, key: str) -> bool:
    """Lief das Modell schon unter der Gruppen-Policy, bevor sie Modelle sperrte, und hat noch kein Admin entschieden?
    Es bleibt dann nutzbar wie zuvor (modellfreigabe.koppeln). Der eigene Schalter kennt keinen Übergang, außer für das,
    was er selbst nicht gesperrt hat: Freigaben mit der Klasse ``unklar`` und das Modell der Spracherkennung."""
    r = _roh(cfg)
    v = r.get(UEBERGANG)
    if isinstance(v, list) and key in v and (not aktiv(cfg) or _unklar_frei(eintrag(cfg, key))):
        return True
    return bool(key) and r.get(SPRACHE) == key and DK.policy_aktiv(cfg)


def _unklar_frei(e: dict | None) -> bool:
    return bool(e and e["zugelassen"] and e["klasse"] == UNKLAR)


def freigegeben(cfg: dict | None, key: str) -> bool:
    """Hat ein Admin das Modell eingestuft und zugelassen? Unabhängig davon, ob die Liste gilt."""
    e = eintrag(cfg, key)
    return bool(e and e["zugelassen"])


def eingestuft(cfg: dict | None, key: str) -> bool:
    """Freigegeben, wie es die Gruppen-Policy verlangt: Die Klasse ist ``lokal`` oder ``extern``, nicht ``unklar``."""
    return freigegeben(cfg, key) and not _unklar_frei(eintrag(cfg, key))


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
    return UNKLAR if gilt(cfg) and not im_uebergang(cfg, key) else LOKAL


def gilt_extern(k: str) -> bool:
    """``unklar`` gilt wie ``extern``; alles außer ``lokal`` ist extern."""
    return k != LOKAL


def zugelassen(cfg: dict | None, key: str) -> bool:
    """Darf das Modell gewählt werden? Gilt die Liste nicht: immer. Sonst nur nach Freigabe durch den Admin."""
    if DK.policy_aktiv(cfg):
        return eingestuft(cfg, key) or im_uebergang(cfg, key)
    return not aktiv(cfg) or freigegeben(cfg, key)


def grund(key: str) -> str:
    return f"Das Modell „{key}“ ist nicht zugelassen. Ein Admin muss es zuerst freigeben."


def setzen(gespeichert: Any, key: str, werte: dict, anbieter_billed: bool, wer: str, jetzt: float,
           policy: bool = False, chatmodelle: Iterable[str] = ()) -> dict:
    """Neue Einstellungen mit geändertem Eintrag für ``key`` (wirft ValueError mit verständlichem Grund).

    ``werte``: klasse, zugelassen, herkunft, lizenz, hosting, modellkarte (fehlende Felder bleiben, wie sie waren).
    ``anbieter_billed``: Modell eines kostenpflichtigen externen Anbieters – kann nicht ``lokal`` sein.
    ``policy``: Die Gruppen-Policy ist an. Dann geht eine Freigabe nur mit ``lokal`` oder ``extern``, und das letzte
    freigegebene der ``chatmodelle`` bleibt freigegeben (ADR-0030)."""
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
    entscheidung = "klasse" in werte or "zugelassen" in werte
    if policy and _unklar_frei(alt) and "zugelassen" not in werte and "klasse" in werte:
        e["zugelassen"] = False   # die alte Freigabe galt für „unklar“; für die neue Klasse entscheidet der Admin neu
    if policy and entscheidung and _unklar_frei(e):
        raise ValueError("Bei eingeschalteter Gruppen-Policy geht die Freigabe nur mit der Klasse „lokal“ oder „extern“")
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
    if entscheidung:
        _entschieden(neu, key)
    if policy:
        letztes_pruefen(gespeichert, neu, chatmodelle)
    return neu


def hat_chatmodell(mz: Any, chatmodelle: Iterable[str]) -> bool:
    """Ist mindestens eines der ``chatmodelle`` eingestuft und freigegeben?"""
    m = clean(mz)["modelle"]
    return any(k in m and m[k]["zugelassen"] and not _unklar_frei(m[k]) for k in chatmodelle)


def letztes_pruefen(alt: Any, neu: Any, chatmodelle: Iterable[str]) -> None:
    """Bei eingeschalteter Gruppen-Policy: Das letzte freigegebene Chatmodell lässt sich nicht sperren."""
    keys = list(chatmodelle)
    if hat_chatmodell(alt, keys) and not hat_chatmodell(neu, keys):
        raise ValueError("Das ist das letzte freigegebene Chatmodell. Erst ein anderes freigeben oder die Gruppen-Policy "
                         "ausschalten")


def _entschieden(neu: dict, key: str) -> None:
    """Ein Admin hat sich das Modell angesehen: kein Übergang mehr, und es braucht keine Meldung mehr."""
    if UEBERGANG in neu:
        neu[UEBERGANG] = [k for k in neu[UEBERGANG] if k != key]
    if GEMELDET in neu:
        neu[GEMELDET] = schluessel([*neu[GEMELDET], key])
    if neu.get(SPRACHE) == key:
        neu[SPRACHE] = ""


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
    return {"aktiv": s["aktiv"], "modelle": out, "klassen": list(KLASSEN), "pflicht": list(PFLICHT_FREIGABE)}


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


def entfernen(gespeichert: Any, key: str, katalog: list[dict], policy: bool = False) -> dict:
    """Eintrag zu ``key`` löschen: Das Modell ist danach wieder „nicht festgelegt“ (Liste aus: Angabe des Anbieters,
    Liste an: ``unklar`` und nicht zugelassen). Wirft ValueError, wenn sonst bei eingeschalteter Liste kein angebotenes
    Modell mehr zugelassen wäre. ``policy``: Die Liste gilt über die Gruppen-Policy; dort steht im ``katalog`` nur, was
    als Chatmodell zählt, und es geht nur darum, ob dieses hier das letzte freigegebene ist."""
    key = str(key or "").strip()
    neu = clean(gespeichert)
    if key not in neu["modelle"]:
        raise ValueError("Für dieses Modell gibt es keinen Eintrag")
    del neu["modelle"][key]
    _entschieden(neu, key)
    if policy:
        letztes_pruefen(gespeichert, neu, [m["key"] for m in katalog or []])
    elif neu["aktiv"]:
        angeboten = {m.get("key") for m in katalog or []}
        if not any(e["zugelassen"] for k, e in neu["modelle"].items() if k in angeboten):
            raise ValueError("Das ist das letzte zugelassene Modell. Erst ein anderes zulassen oder die Liste ausschalten")
    return neu
