"""Prüfpunkte im Agentenlauf (KI-Strategie P0.1) – HA-frei.

Spätere Prüfungen (Datenklasse, Scanner, Ausgangskontrolle, Herkunft, Mengengrenzen, Not-Aus …) hängen sich hier ein,
statt ``agent.py`` jedes Mal zu ändern. ``agent.py`` ruft jeden der vier Prüfpunkte an genau einer Stelle auf:

- ``vor_modell(lauf, modell, nachrichten)``  vor jedem Modellaufruf eines Laufs (``Manager._run``)
- ``vor_werkzeug(lauf, werkzeug, argumente)`` nach den Freigaben, vor dem Werkzeug (``ToolContext._execute``)
- ``nach_werkzeug(lauf, werkzeug, ergebnis)`` nach dem Werkzeug, vor dem Kürzen des Ergebnisses (``ToolContext._execute``)
- ``vor_ausgang(lauf, ziel, inhalt)``         vor einem Werkzeug mit Ziel im Netz (Host bekannt, ``ToolContext._execute``)

Eine Prüfung ist eine Funktion (sync oder async) mit denselben Argumenten wie ihr Prüfpunkt. Sie gibt eine
``Entscheidung`` zurück (oder ``None`` = erlaubt). Das Paket meldet seine Prüfungen in ``governance_anmelden()`` an::

    from . import governance as GV

    def _gate(lauf, modell, nachrichten):
        if lauf.extern and ...:
            return GV.gesperrt("Datenklasse intern erfordert ein lokales Modell")
        return None

    def governance_anmelden() -> None:
        GV.anmelden(GV.VOR_MODELL, "datenklasse", _gate, reihenfolge=10)

Dazu steht sein Modulname einmal in ``PAKETE`` (eine Zeile je Paket). Die Pakete werden schon beim Import dieses Moduls
geladen und angemeldet: Home Assistant importiert die Integration im Executor, ein Import erst beim ersten Prüfpunkt
wäre ein blockierender Aufruf im Event-Loop (HA warnt dann). Nach ``zuruecksetzen()`` meldet der nächste Prüfpunkt sie
erneut an (die Module sind dann schon geladen). Ein Paket, das sich nicht laden oder anmelden
lässt, sperrt alle Prüfpunkte (fail closed), bis der Fehler behoben ist.

Regeln:
- **Strengste Entscheidung gewinnt:** gesperrt > umleiten > fragen > erlaubt. Bei Gleichstand gilt die erste in der
  Reihenfolge (``reihenfolge``, dann Anmeldung). Eine Sperre bricht die weiteren Prüfungen ab.
- **Fail closed:** Wirft eine Prüfung oder liefert sie etwas anderes als eine Entscheidung, gilt „gesperrt“; der Fehler
  wird geloggt.
- **Ohne angemeldete Prüfung:** „erlaubt“ ohne weitere Arbeit; ``aktiv(punkt)`` sagt dem Aufrufer, ob er teure
  Argumente (z. B. die Nachrichten) überhaupt bauen muss.
- Was ein Prüfpunkt mit „fragen“ und „umleiten“ anfangen kann, steht bei ``ERLAUBT_AN``. Eine dort nicht vorgesehene
  Entscheidung wird zu „gesperrt“ (fail closed).
- ``nach_werkzeug`` darf das Ergebnis ersetzen (``Entscheidung.inhalt``, z. B. geschwärzt); die nächste Prüfung sieht
  schon den ersetzten Inhalt. ``Entscheidung.felder`` landet am Werkzeugergebnis unter ``governance`` (z. B. Herkunft).

Admin-Einstellungen der Pakete liegen gemeinsam unter ``STORE_KEY`` (``governance``) in der Admin-Konfiguration
(``.storage/llmitmir.config``), je Paket ein Unterschlüssel – siehe ``einstellungen``. Standardwerte stehen im jeweiligen
Paket, nicht in ``storage.py``.
"""
from __future__ import annotations

import importlib
import inspect
import logging
from dataclasses import dataclass, field
from typing import Any, Callable

from .const import GOVERNANCE_KEY

_LOGGER = logging.getLogger(__name__)

# Prüfpunkte
VOR_MODELL = "vor_modell"
VOR_WERKZEUG = "vor_werkzeug"
NACH_WERKZEUG = "nach_werkzeug"
VOR_AUSGANG = "vor_ausgang"
PUNKTE = (VOR_MODELL, VOR_WERKZEUG, NACH_WERKZEUG, VOR_AUSGANG)

# Entscheidungen, von mild nach streng
ERLAUBT = "erlaubt"
FRAGEN = "fragen"
UMLEITEN = "umleiten"
GESPERRT = "gesperrt"
ARTEN = (ERLAUBT, FRAGEN, UMLEITEN, GESPERRT)
_STRENGE = {ERLAUBT: 0, FRAGEN: 1, UMLEITEN: 2, GESPERRT: 3}

# Welche Entscheidungen ein Prüfpunkt umsetzen kann (alles andere wird „gesperrt“):
# vor_modell umleiten = anderes Modell (``ziel`` = Modellschlüssel); vor_werkzeug fragen = Rückfrage an die Person,
# im unbeaufsichtigten Lauf abgelehnt.
ERLAUBT_AN = {
    VOR_MODELL: (ERLAUBT, UMLEITEN, GESPERRT),
    VOR_WERKZEUG: (ERLAUBT, FRAGEN, GESPERRT),
    NACH_WERKZEUG: (ERLAUBT, GESPERRT),
    VOR_AUSGANG: (ERLAUBT, FRAGEN, GESPERRT),
}

# Gemeinsamer Schlüssel der Admin-Einstellungen aller Governance-Pakete (Admin-Konfiguration, je Paket ein Unterschlüssel)
STORE_KEY = GOVERNANCE_KEY

# Module, die Prüfungen anmelden (relativ zu diesem Paket, z. B. "datenklasse"). Eine Zeile je Paket.
PAKETE: tuple[str, ...] = (
    "rechte",        # Rechte-Rollen: Werkbank ohne „Erweitert“ gesperrt (P0.23)
    "modellfreigabe",  # neue Modelle gesperrt, bis ein Admin sie freigibt (E3)
    "modellgate",    # Datenklasse: ab „intern“ nur lokale Modelle (P0.4)
)


@dataclass(frozen=True)
class Entscheidung:
    """Ergebnis einer Prüfung oder eines ganzen Prüfpunkts."""

    art: str = ERLAUBT
    grund: str = ""
    ziel: str | None = None          # umleiten: wohin (vor_modell: Modellschlüssel)
    inhalt: str | None = None        # nach_werkzeug: ersetzter Inhalt (z. B. geschwärzt)
    felder: dict = field(default_factory=dict)  # nach_werkzeug: Merkmale am Ergebnis (z. B. Herkunft)
    pruefung: str = ""               # Name der Prüfung, die entschieden hat (vom Prüfpunkt gesetzt)

    @property
    def erlaubt(self) -> bool:
        return self.art == ERLAUBT

    @property
    def gesperrt(self) -> bool:
        return self.art == GESPERRT


ERLAUBT_OHNE_PRUEFUNG = Entscheidung()


def erlaubt(grund: str = "", **kw: Any) -> Entscheidung:
    return Entscheidung(ERLAUBT, grund, **kw)


def fragen(grund: str) -> Entscheidung:
    return Entscheidung(FRAGEN, grund)


def gesperrt(grund: str) -> Entscheidung:
    return Entscheidung(GESPERRT, grund)


def umleiten(ziel: str, grund: str) -> Entscheidung:
    return Entscheidung(UMLEITEN, grund, ziel=ziel)


@dataclass(frozen=True)
class Lauf:
    """Was eine Prüfung über den laufenden Agenten wissen darf. ``kontext`` ist der ``ToolContext`` (nur lesen)."""

    art: str                 # chat, code, cowork, voice, sub, task, tile (audit.AGENT_KINDS)
    user_id: str
    chat_id: str
    run_id: str
    agent_id: str = ""
    projekt_id: str = ""
    modell: str = ""
    extern: bool = False      # Modell eines externen Anbieters
    unbeaufsichtigt: bool = False  # geplante Aufgabe oder Kachel-Lauf: niemand, den man fragen kann
    teilaufgabe: bool = False
    kontext: Any = None


@dataclass(frozen=True)
class _Eintrag:
    punkt: str
    name: str
    pruefung: Callable[..., Any]
    reihenfolge: int
    nr: int
    liest_inhalt: bool = True


_REGISTRY: dict[str, list[_Eintrag]] = {p: [] for p in PUNKTE}
_zaehler = 0
_geladen = False
_ladefehler: list[str] = []


def anmelden(punkt: str, name: str, pruefung: Callable[..., Any], reihenfolge: int = 100, *,
             liest_inhalt: bool = True) -> None:
    """Eine Prüfung an einem Prüfpunkt anmelden. Kleinere ``reihenfolge`` läuft zuerst; Namen sind je Punkt eindeutig.

    ``liest_inhalt=False``: Die Prüfung braucht an ``vor_modell`` die Nachrichten nicht. Gilt das für alle, baut
    ``agent.py`` sie nicht extra und übergibt eine leere Liste."""
    global _zaehler
    if punkt not in _REGISTRY:
        raise ValueError(f"Unbekannter Prüfpunkt: {punkt}")
    if not name or any(e.name == name for e in _REGISTRY[punkt]):
        raise ValueError(f"Prüfung „{name}“ ist an {punkt} schon angemeldet")
    if not callable(pruefung):
        raise ValueError(f"Prüfung „{name}“ ist nicht aufrufbar")
    _zaehler += 1
    _REGISTRY[punkt].append(_Eintrag(punkt, name, pruefung, int(reihenfolge), _zaehler, liest_inhalt))
    _REGISTRY[punkt].sort(key=lambda e: (e.reihenfolge, e.nr))


def abmelden(punkt: str, name: str) -> bool:
    before = len(_REGISTRY.get(punkt, []))
    _REGISTRY[punkt] = [e for e in _REGISTRY.get(punkt, []) if e.name != name]
    return len(_REGISTRY[punkt]) != before


def pruefungen(punkt: str) -> list[str]:
    """Namen der angemeldeten Prüfungen in der Reihenfolge, in der sie laufen."""
    _laden()
    return [e.name for e in _REGISTRY.get(punkt, [])]


def zuruecksetzen() -> None:
    """Alle Anmeldungen vergessen (für Tests)."""
    global _geladen
    for p in PUNKTE:
        _REGISTRY[p] = []
    _ladefehler.clear()
    _geladen = False


def _laden() -> None:
    """Die Pakete aus ``PAKETE`` einmal importieren und ihre Prüfungen anmelden (``governance_anmelden()``)."""
    global _geladen
    if _geladen:
        return
    _geladen = True
    for mod in PAKETE:
        try:
            importlib.import_module(f".{mod}", __package__).governance_anmelden()
        except Exception:  # noqa: BLE001 - ein kaputtes Paket darf nicht still wegfallen (fail closed)
            _LOGGER.exception("Governance: Paket %s lässt sich nicht laden – alle Prüfpunkte sperren", mod)
            _ladefehler.append(mod)


def aktiv(punkt: str) -> bool:
    """Gibt es an diesem Prüfpunkt etwas zu prüfen? Ohne Prüfung spart sich der Aufrufer jede Vorarbeit."""
    _laden()
    return bool(_REGISTRY.get(punkt)) or bool(_ladefehler)


def liest_inhalt(punkt: str) -> bool:
    """Braucht eine der angemeldeten Prüfungen den Inhalt (die Nachrichten vor dem Modell)?"""
    _laden()
    return any(e.liest_inhalt for e in _REGISTRY.get(punkt, []))


def strenger(a: Entscheidung, b: Entscheidung) -> Entscheidung:
    """Die strengere von zwei Entscheidungen; bei Gleichstand die erste."""
    return b if _STRENGE.get(b.art, 3) > _STRENGE.get(a.art, 3) else a


async def _pruefen(punkt: str, *args: Any) -> Entscheidung:
    if not aktiv(punkt):
        return ERLAUBT_OHNE_PRUEFUNG
    if _ladefehler:
        return Entscheidung(GESPERRT, "Eine Prüfung konnte nicht geladen werden – aus Sicherheitsgründen gesperrt.",
                            pruefung=f"laden:{_ladefehler[0]}")
    gesamt = ERLAUBT_OHNE_PRUEFUNG
    inhalt: str | None = None
    felder: dict = {}
    args_l = list(args)
    for e in list(_REGISTRY[punkt]):
        try:
            r = e.pruefung(*args_l)
            if inspect.isawaitable(r):
                r = await r
            if r is None:
                r = ERLAUBT_OHNE_PRUEFUNG
            if not isinstance(r, Entscheidung) or r.art not in ARTEN:
                raise TypeError(f"keine Entscheidung: {type(r).__name__}")
            if r.art not in ERLAUBT_AN[punkt]:
                raise ValueError(f"„{r.art}“ ist an {punkt} nicht vorgesehen")
            if r.art == UMLEITEN and not r.ziel:
                raise ValueError("umleiten ohne Ziel")
        except Exception as ex:  # noqa: BLE001 - fail closed: eine kaputte Prüfung sperrt
            _LOGGER.exception("Governance: Prüfung %s an %s fehlgeschlagen – gesperrt", e.name, punkt)
            return Entscheidung(GESPERRT, f"Prüfung „{e.name}“ fehlgeschlagen ({type(ex).__name__}) – aus "
                                          "Sicherheitsgründen gesperrt.", pruefung=e.name)
        r = Entscheidung(r.art, r.grund, r.ziel, r.inhalt, dict(r.felder), e.name)
        if r.gesperrt:
            return r
        if punkt == NACH_WERKZEUG:
            if r.inhalt is not None:
                inhalt = r.inhalt
                args_l[2] = r.inhalt  # die nächste Prüfung sieht den ersetzten Inhalt
            felder.update(r.felder)
        gesamt = strenger(gesamt, r)
    if inhalt is not None or felder:
        gesamt = Entscheidung(gesamt.art, gesamt.grund, gesamt.ziel, inhalt, felder, gesamt.pruefung)
    return gesamt


async def vor_modell(lauf: Lauf, modell: str, nachrichten: list[dict]) -> Entscheidung:
    """Vor jedem Modellaufruf: erlaubt, umleiten (anderes Modell) oder gesperrt."""
    return await _pruefen(VOR_MODELL, lauf, modell, nachrichten)


async def vor_werkzeug(lauf: Lauf, werkzeug: str, argumente: dict) -> Entscheidung:
    """Vor einem Werkzeug (nach den vorhandenen Freigaben): erlaubt, fragen oder gesperrt."""
    return await _pruefen(VOR_WERKZEUG, lauf, werkzeug, argumente)


async def nach_werkzeug(lauf: Lauf, werkzeug: str, ergebnis: str) -> Entscheidung:
    """Nach einem erfolgreichen Werkzeug, vor dem Kürzen: erlaubt (ggf. mit ersetztem Inhalt) oder gesperrt."""
    return await _pruefen(NACH_WERKZEUG, lauf, werkzeug, ergebnis)


async def vor_ausgang(lauf: Lauf, ziel: dict, inhalt: dict) -> Entscheidung:
    """Vor einem Werkzeug, das ins Netz geht (``ziel`` mit ``host``): erlaubt, fragen oder gesperrt."""
    return await _pruefen(VOR_AUSGANG, lauf, ziel, inhalt)


def einstellungen(cfg: dict | None, paket: str) -> dict:
    """Admin-Einstellungen eines Pakets aus der Admin-Konfiguration (leer, wenn nichts eingestellt ist)."""
    g = (cfg or {}).get(STORE_KEY)
    v = g.get(paket) if isinstance(g, dict) else None
    return v if isinstance(v, dict) else {}


def protokoll(punkt: str, e: Entscheidung) -> dict:
    """Felder für das Zugriffsprotokoll (audit.EV_RULE): welche Prüfung an welchem Punkt – nie Inhalte oder Gründe."""
    return {"target": {"object": f"{punkt}: {e.pruefung or '?'}"[:120]},
            "outcome": "denied" if e.gesperrt else "ok", "decision": "rule"}


# Pakete beim Import laden (im Executor von Home Assistant), nicht erst im Event-Loop beim ersten Prüfpunkt
_laden()
