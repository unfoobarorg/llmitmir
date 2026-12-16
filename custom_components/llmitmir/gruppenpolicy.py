"""Gruppen-Policy: Datenmodell und Berechnung der wirksamen Policy (KI-Strategie P0.21, HA-frei).

Eine **Policy** ist ein Satz Grenzen, den ein Admin je Einheit des Organisationsbaums (``org.py``) festlegt
(ADR-0025: Policy-Träger ist die Org-Einheit). Andere Pakete lesen die geltenden Werte **nur** über
``wirksam(cfg, person, projekt, aufgabe)`` und setzen sie selbst durch; dieses Modul rechnet nur.

Felder einer Policy (``None`` heißt jeweils „keine Vorgabe“):

- ``modelle``               erlaubte Modelle (Schlüssel wie im Modellmenü)
- ``werkzeuggruppen``       erlaubte Werkzeuggruppen (``web``, ``dav``, ``mail`` …)
- ``nur_lesen``             Werkzeuggruppen, die nur lesen dürfen (Pflicht „nur lesen“ je Werkzeugtyp; Liste, leer = keine)
- ``domains``               erlaubte Ziel-Domains; ``*.beispiel.de`` deckt alle Unterdomains, nicht die Domain selbst
- ``max_freigabe_stunden``  längste Dauer einer Dauerfreigabe („Immer erlauben“, P0.16)
- ``lebensdauer_tage``      Standard-Lebensdauer von Chats (``retention.py``, P1.5)
- ``max_modellaufrufe``     höchstens so viele Modellaufrufe je Chat

**Strengste Regel gewinnt** (ADR-0025, feldweise): erlaubte Listen werden geschnitten, ``nur_lesen`` vereinigt, Zahlen
nehmen das Minimum. ``strengste(a, b)`` ist kommutativ; „keine Vorgabe“ verliert immer gegen eine Vorgabe.

**Wer gehört zu welcher Gruppe** (Annahmen, ADR-0025 lässt das offen):

- Gruppen einer Person sind ihre Stammeinheit **und** die Einheiten, die sie leitet (Leitung und Stellvertretung),
  jeweils mit allen übergeordneten Einheiten. Eine Policy an einer Gruppe gilt also auch in den Teams darunter.
- Hat keine dieser Einheiten eine Policy (oder ist die Organisation aus), gilt die **Standard-Policy**.
- Die Standard-Policy gilt nur für diese Personen, nicht zusätzlich für Mitglieder einer Einheit mit Policy.

**Vererbung:** Projekt erbt von den Gruppen der Person, Aufgabe vom Projekt. Projekt und Aufgabe können nur
verschärfen (``projekt["gruppenpolicy"]``, ``aufgabe["gruppenpolicy"]``); was dort lockerer ist, wird überstimmt.
Lockern geht nur mit einer **Ausnahme** des Admins je Projekt (``ausnahmen`` in der Admin-Konfiguration, mit Admin,
Grund und Zeit, optional befristet). Den Protokolleintrag schreibt der Aufrufer (``protokoll_ausnahme``, P0.22).

**Hauptschalter** (ADR-0023): Ohne aktive Policy liefert ``wirksam`` ``aktiv=False`` und eine Policy ohne Vorgaben –
die Pakete verhalten sich dann wie bisher.

Speicherort: Admin-Konfiguration ``governance`` → ``gruppenpolicy``::

    {"aktiv": bool, "standard": {Policy}, "gruppen": {Einheit: {Policy}}, "ausnahmen": {Projekt: {Ausnahme}}}
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from . import org as ORG

PAKET = "gruppenpolicy"   # Unterschlüssel unter ``governance`` (governance.einstellungen)

# Felder
MODELLE, WERKZEUGGRUPPEN, NUR_LESEN, DOMAINS = "modelle", "werkzeuggruppen", "nur_lesen", "domains"
MAX_FREIGABE, LEBENSDAUER, MAX_AUFRUFE = "max_freigabe_stunden", "lebensdauer_tage", "max_modellaufrufe"
LISTEN = (MODELLE, WERKZEUGGRUPPEN, DOMAINS)      # erlaubt: Schnittmenge
VEREINIGT = (NUR_LESEN,)                          # Pflicht: Vereinigung
ZAHLEN = (MAX_FREIGABE, LEBENSDAUER, MAX_AUFRUFE)  # Höchstwert: Minimum
FELDER = LISTEN + VEREINIGT + ZAHLEN

# Grenzen der Zahlen (Untergrenze 1: „0“ hieße bei der Lebensdauer „aus“, also gerade keine Grenze)
GRENZEN = {MAX_FREIGABE: (1, 24 * 365), LEBENSDAUER: (1, 3650), MAX_AUFRUFE: (1, 100_000)}
MAX_EINTRAEGE = 500
MAX_GRUND = 500

# Quellen (für die Wirksamkeitsanzeige, P0.24)
Q_STANDARD, Q_EINHEIT, Q_PROJEKT, Q_AUSNAHME, Q_AUFGABE = "standard", "einheit", "projekt", "ausnahme", "aufgabe"

_GRUPPE = re.compile(r"^[a-z0-9_-]{1,40}$")
_DOMAIN = re.compile(r"^(\*\.)?[a-z0-9]([a-z0-9-]{0,62}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,62}[a-z0-9])?)*$")
_PROJEKT = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")


def leer() -> dict:
    """Eine Policy ohne Vorgaben (so verhält sich LLMitMir ohne Gruppen-Policy)."""
    return {MODELLE: None, WERKZEUGGRUPPEN: None, NUR_LESEN: [], DOMAINS: None,
            MAX_FREIGABE: None, LEBENSDAUER: None, MAX_AUFRUFE: None}


def leer_einstellungen() -> dict:
    return {"aktiv": False, "standard": leer(), "gruppen": {}, "ausnahmen": {}}


# ---------------------------------------------------------------------------------------------------------------------
# Prüfen


def _liste(werte: Any, feld: str, muster: re.Pattern | None, laenge: int = 200) -> list[str]:
    if not isinstance(werte, (list, tuple)):
        raise ValueError(f"{feld}: eine Liste erwartet.")
    out: list[str] = []
    for v in werte:
        v = str(v or "").strip()
        if feld == DOMAINS:
            v = v.lower().rstrip(".")
        if not v:
            continue
        if len(v) > laenge or (muster is not None and not muster.match(v)):
            raise ValueError(f"{feld}: „{v[:60]}“ ist kein gültiger Eintrag.")
        if v not in out:
            out.append(v)
    if len(out) > MAX_EINTRAEGE:
        raise ValueError(f"{feld}: höchstens {MAX_EINTRAEGE} Einträge.")
    return out


def _zahl(wert: Any, feld: str) -> int | None:
    if wert is None or wert == "":
        return None
    if isinstance(wert, bool):
        raise ValueError(f"{feld}: eine ganze Zahl erwartet.")
    try:
        n = int(wert)
    except (TypeError, ValueError):
        raise ValueError(f"{feld}: eine ganze Zahl erwartet.") from None
    if n != wert and not (isinstance(wert, str) and wert.strip() == str(n)):
        raise ValueError(f"{feld}: eine ganze Zahl erwartet.")
    lo, hi = GRENZEN[feld]
    if not lo <= n <= hi:
        raise ValueError(f"{feld}: zwischen {lo} und {hi}.")
    return n


def clean_policy(raw: Any, nur: tuple[str, ...] = FELDER) -> dict:
    """Eine Policy prüfen und normalisieren. Unbekannte Felder fallen weg; ``None`` bleibt „keine Vorgabe“.

    Eine leere erlaubte Liste (``[]``) ist eine Vorgabe: nichts erlaubt. ``nur``: nur diese Felder übernehmen (der
    Rest bleibt ohne Vorgabe), z. B. für Ausnahmen.
    """
    raw = raw if isinstance(raw, dict) else {}
    out = leer()
    for f in nur:
        v = raw.get(f)
        if f in ZAHLEN:
            out[f] = _zahl(v, f)
        elif f == NUR_LESEN:
            out[f] = _liste(v, f, _GRUPPE) if v is not None else []
        elif v is not None:
            out[f] = _liste(v, f, _DOMAIN if f == DOMAINS else _GRUPPE if f == WERKZEUGGRUPPEN else None,
                            253 if f == DOMAINS else 200)
    return out


def _ausnahme(raw: Any, pid: str) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    werte = raw.get("werte") if isinstance(raw.get("werte"), dict) else {}
    felder = tuple(f for f in FELDER if f in werte)
    if not felder:
        raise ValueError(f"Ausnahme für Projekt „{pid}“: keine Felder.")
    admin = str(raw.get("admin") or "").strip()
    grund = str(raw.get("grund") or "").strip()[:MAX_GRUND]
    if not admin or not grund:
        raise ValueError(f"Ausnahme für Projekt „{pid}“: Admin und Grund sind Pflicht.")
    am = raw.get("am")
    bis = raw.get("bis")
    if not isinstance(am, (int, float)) or isinstance(am, bool):
        raise ValueError(f"Ausnahme für Projekt „{pid}“: Zeitpunkt fehlt.")
    if bis is not None and (not isinstance(bis, (int, float)) or isinstance(bis, bool) or bis <= am):
        raise ValueError(f"Ausnahme für Projekt „{pid}“: „bis“ muss nach dem Zeitpunkt liegen.")
    p = clean_policy(werte, felder)
    return {"werte": {f: p[f] for f in felder}, "admin": admin, "grund": grund, "am": float(am),
            "bis": float(bis) if bis is not None else None}


def clean(raw: Any, org: dict | None = None) -> dict:
    """Einstellungen aus der Admin-Oberfläche prüfen. Mit ``org`` müssen die Einheiten dort existieren."""
    raw = raw if isinstance(raw, dict) else {}
    out = leer_einstellungen()
    out["aktiv"] = bool(raw.get("aktiv"))
    out["standard"] = clean_policy(raw.get("standard"))
    einheiten = (org or {}).get("units") or {}
    gruppen = raw.get("gruppen") if isinstance(raw.get("gruppen"), dict) else {}
    for uid, pol in gruppen.items():
        uid = str(uid or "").strip()
        if org is not None and uid not in einheiten:
            raise ValueError(f"Policy für eine Einheit, die es nicht gibt („{uid[:40]}“).")
        out["gruppen"][uid] = clean_policy(pol)
    ausnahmen = raw.get("ausnahmen") if isinstance(raw.get("ausnahmen"), dict) else {}
    for pid, a in ausnahmen.items():
        pid = str(pid or "").strip()
        if not _PROJEKT.match(pid):
            raise ValueError("Ungültige Kennung eines Projekts.")
        out["ausnahmen"][pid] = _ausnahme(a, pid)
    return out


def stored(raw: Any) -> dict:
    """Die gespeicherten Einstellungen, auch wenn sie fehlen oder beschädigt sind.

    Beschädigt heißt hier **fail closed**: Eine aktive, aber unlesbare Policy wird nicht zu „aus“, sondern zu einer
    Policy, die nichts erlaubt (keine Modelle, keine Werkzeuge, keine Domains). Der Admin sieht und behebt den Fehler.
    """
    if not isinstance(raw, dict) or not raw:
        return leer_einstellungen()
    try:
        return clean(raw)
    except ValueError:
        if not raw.get("aktiv"):
            return leer_einstellungen()
        zu = leer() | {MODELLE: [], WERKZEUGGRUPPEN: [], DOMAINS: []}
        return {"aktiv": True, "standard": zu, "gruppen": {}, "ausnahmen": {}, "beschaedigt": True}


def einstellungen(cfg: dict | None) -> dict:
    """Die Einstellungen aus der Admin-Konfiguration (``governance`` → ``gruppenpolicy``)."""
    g = (cfg or {}).get("governance")
    return stored(g.get(PAKET) if isinstance(g, dict) else None)


# ---------------------------------------------------------------------------------------------------------------------
# Strengste Regel


def _domain_deckt(muster: str, domain: str) -> bool:
    """Deckt ``muster`` die Domain bzw. das Muster ``domain`` ab? ``*.a.de`` deckt ``x.a.de`` und ``*.x.a.de``."""
    if muster == domain:
        return True
    if muster.startswith("*."):
        basis = muster[2:]
        rest = domain[2:] if domain.startswith("*.") else domain
        return rest.endswith("." + basis) or (domain.startswith("*.") and rest == basis)
    return False


def _domains_schnitt(a: list[str], b: list[str]) -> list[str]:
    out: list[str] = []
    for x in a:
        for y in b:
            z = x if _domain_deckt(y, x) else y if _domain_deckt(x, y) else None
            if z is not None and z not in out:
                out.append(z)
    return out


def _schnitt(feld: str, a: list[str] | None, b: list[str] | None) -> list[str] | None:
    if a is None:
        return list(b) if b is not None else None
    if b is None:
        return list(a)
    if feld == DOMAINS:
        return _domains_schnitt(a, b)
    return [x for x in a if x in b]


def strengste(a: dict, b: dict) -> dict:
    """Feldweise die strengere Regel aus zwei Policies."""
    out = leer()
    for f in LISTEN:
        out[f] = _schnitt(f, a.get(f), b.get(f))
    for f in VEREINIGT:
        out[f] = list(dict.fromkeys([*(a.get(f) or []), *(b.get(f) or [])]))
    for f in ZAHLEN:
        werte = [v for v in (a.get(f), b.get(f)) if v is not None]
        out[f] = min(werte) if werte else None
    return out


def lockerungen(basis: dict, neu: dict) -> list[str]:
    """Felder, in denen ``neu`` lockerer ist als ``basis`` (für die Admin-Ansicht und Prüfungen in P0.22)."""
    streng = strengste(basis, neu)
    out = []
    for f in FELDER:
        a, b = streng[f], neu.get(f)
        if f in LISTEN or f in VEREINIGT:
            gleich = (a is None and b is None) or (a is not None and b is not None and sorted(a) == sorted(b))
        else:
            gleich = a == b
        if not gleich:
            out.append(f)
    return out


def domain_erlaubt(policy: dict, host: str) -> bool:
    """Ist ``host`` nach der Policy ein erlaubtes Ziel? Ohne Vorgabe immer ja (für P0.9)."""
    erlaubt = policy.get(DOMAINS)
    if erlaubt is None:
        return True
    host = str(host or "").strip().lower().rstrip(".")
    return bool(host) and any(_domain_deckt(m, host) for m in erlaubt)


# ---------------------------------------------------------------------------------------------------------------------
# Wirksame Policy


@dataclass(frozen=True)
class Wirksam:
    """Die für eine Person (in einem Projekt, einer Aufgabe) geltende Policy."""

    aktiv: bool                      # Hauptschalter (ADR-0023); aus = keine Vorgaben
    policy: dict                     # Felder siehe oben
    gruppen: tuple[str, ...] = ()    # Einheiten, deren Policy eingeflossen ist (leer = Standard-Policy)
    quellen: dict = field(default_factory=dict)  # Feld → [Quelle], die eine Vorgabe beigetragen hat
    ausnahme: bool = False           # eine Admin-Ausnahme des Projekts hat gelockert

    def get(self, feld: str) -> Any:
        return self.policy.get(feld)


def einheiten_der_person(org: dict, person: str) -> list[str]:
    """Einheiten, deren Policy für die Person gilt: Stammeinheit und geleitete Einheiten, jeweils mit allen darüber."""
    if not (org or {}).get("enabled"):
        return []
    units = (org or {}).get("units") or {}
    start = [u for u, _k in ORG.led_units(org, person)]
    h = ORG.home_unit(org, person)
    if h:
        start.insert(0, h)
    out: list[str] = []
    for uid in start:
        while uid and uid in units and uid not in out:
            out.append(uid)
            uid = units[uid].get("parent")
    return out


def _mit_quelle(stand: dict, quellen: dict, neu: dict, quelle: str) -> dict:
    """``neu`` streng einrechnen und merken, welche Quelle eine Vorgabe beigetragen hat."""
    ergebnis = strengste(stand, neu)
    for f in FELDER:
        v = neu.get(f)
        if v is None or (f in VEREINIGT and not v):
            continue
        if f in ZAHLEN:
            if ergebnis[f] != v:
                continue                    # ein strengerer Wert steht schon
            if stand.get(f) is not None and v < stand[f]:
                quellen[f] = []             # dieser Wert ersetzt den bisherigen: nur noch diese Quelle
        quellen.setdefault(f, []).append(quelle)
    return ergebnis


def wirksam(cfg: dict | None, person: str, projekt: dict | None = None, aufgabe: dict | None = None,
            *, jetzt: float | None = None) -> Wirksam:
    """Die geltende Policy für ``person`` (Benutzer-ID), optional in ``projekt`` und für ``aufgabe``.

    ``cfg`` ist die Admin-Konfiguration (mit ``org`` und ``governance``), ``projekt``/``aufgabe`` die gespeicherten
    Objekte (``id``, optional ``gruppenpolicy``). ``jetzt`` (Unix-Zeit) prüft die Frist einer Ausnahme; ohne ``jetzt``
    gilt eine befristete Ausnahme als abgelaufen (fail closed).
    """
    e = einstellungen(cfg)
    if not e["aktiv"]:
        return Wirksam(False, leer())
    org = ORG.stored((cfg or {}).get("org"))
    quellen: dict[str, list[str]] = {}
    gruppen = tuple(u for u in einheiten_der_person(org, person) if u in e["gruppen"])
    stand = leer()
    if gruppen:
        for uid in gruppen:
            stand = _mit_quelle(stand, quellen, e["gruppen"][uid], f"{Q_EINHEIT}:{uid}")
    else:
        stand = _mit_quelle(stand, quellen, e["standard"], Q_STANDARD)
    gelockert = False
    if projekt:
        pid = str(projekt.get("id") or "")
        a = e["ausnahmen"].get(pid)
        if pid and a and (a["bis"] is None or (jetzt is not None and jetzt < a["bis"])):
            for f, v in a["werte"].items():
                stand[f] = v if f not in VEREINIGT else list(v or [])
                quellen[f] = [f"{Q_AUSNAHME}:{pid}"] if (v is not None and v != []) else []
            gelockert = True
        eigen = _eigene(projekt)
        if eigen is not None:
            stand = _mit_quelle(stand, quellen, eigen, f"{Q_PROJEKT}:{pid}")
    if aufgabe:
        eigen = _eigene(aufgabe)
        if eigen is not None:
            stand = _mit_quelle(stand, quellen, eigen, f"{Q_AUFGABE}:{aufgabe.get('id') or ''}")
    quellen = {f: q for f, q in quellen.items() if q}
    return Wirksam(True, stand, gruppen, quellen, gelockert)


def _eigene(obj: dict) -> dict | None:
    """Die Verschärfung an einem Projekt oder einer Aufgabe; unlesbar heißt: nichts erlaubt (fail closed)."""
    raw = obj.get(PAKET)
    if raw is None:
        return None
    try:
        return clean_policy(raw)
    except ValueError:
        return leer() | {MODELLE: [], WERKZEUGGRUPPEN: [], DOMAINS: []}


# ---------------------------------------------------------------------------------------------------------------------
# Ausnahmen (nur Admin; Protokoll schreibt der Aufrufer)


def ausnahme_setzen(einst: dict, projekt_id: str, werte: dict, admin: str, grund: str, am: float,
                    bis: float | None = None) -> dict:
    """Neue Einstellungen mit einer Ausnahme für ``projekt_id``. ``werte`` enthält nur die gelockerten Felder."""
    neu = stored(einst)
    roh = {**neu, "ausnahmen": {**neu["ausnahmen"], str(projekt_id): {
        "werte": werte, "admin": admin, "grund": grund, "am": am, "bis": bis}}}
    return clean(roh)


def ausnahme_entfernen(einst: dict, projekt_id: str) -> dict:
    neu = stored(einst)
    neu["ausnahmen"].pop(str(projekt_id), None)
    return neu


def protokoll_ausnahme(projekt_id: str, felder: list[str] | tuple[str, ...], entfernt: bool = False) -> dict:
    """Felder für den Eintrag ``admin_action`` im Zugriffsprotokoll – Projekt und Feldnamen, keine Werte, kein Grund."""
    art = "entfernt" if entfernt else ", ".join(f for f in FELDER if f in felder)
    return {"target": {"object": f"Gruppen-Policy: Ausnahme {projekt_id}: {art}"[:120]}, "outcome": "ok"}
