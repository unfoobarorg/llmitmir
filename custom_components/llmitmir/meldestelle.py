"""Meldestelle: eine Stelle für alles, was Admins wissen müssen (ADR-0029) – ohne Home Assistant, unit-getestet.

Neuer Auslöser, zwei Schritte:

1. Unten in ``ARTEN`` eine ``Art`` eintragen: feste Kennung, ob sie eilt, Titel fürs Panel und der **feste** Satz, der
   nach außen geht. Beide Texte brauchen eine englische Fassung in ``locales/en.json``.
2. An der Stelle, an der es passiert: ``await manager.meldestelle.melden("kennung", schluessel, [Angaben])``.
   ``schluessel`` fasst Gleiches zusammen (z. B. die Kennung des Anbieters), ``Angaben`` stehen nur im Admin-Bereich.
   Hat sich die Sache von selbst erledigt: ``await manager.meldestelle.behoben(["kennung"], schluessel)``.
   Beides wirft nur bei unbekannter Kennung einen Fehler, nie wegen des Versands.

**Was nach außen geht:** Ein Kanal bekommt nie eine Meldung zu sehen, sondern eine ``Nachricht``. Die entsteht in
``nachricht()`` allein aus den Kennungen der Arten, der Sprache und der Basisadresse. Namen, Modelle, Projekttitel oder
Fehlertexte können deshalb gar nicht hineingeraten; ein KI-Modell ist nirgends beteiligt.

**Versand:** Eilige Meldungen gehen gleich hinaus (höchstens eine Nachricht je ``ABSTAND_SOFORT`` und Person), alles
andere einmal am Tag gesammelt. Je Meldung steht fest, wer sie über welchen Kanal schon hat; gespeichert wird nach jeder
einzelnen Nachricht. Bei Fehlern gibt es ``WARTEN`` Wiederholungen, danach ruht der Versand bis zur nächsten
Sammelzeit. Ein Fehler des Versands ist nie selbst eine Meldung (sonst entstünde eine Schleife), er steht als Störung
im Admin-Bereich.

Ein weiterer Kanal erfüllt ``Kanal`` und wird der Meldestelle übergeben (``meldekanaele.einrichten``).
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Awaitable, Callable, Iterable, Protocol
from urllib.parse import urlsplit

from . import i18n as I18N

_LOGGER = logging.getLogger(__name__)

STORE_KEY = "meldestelle"   # Einstellungen in der Admin-Konfiguration
MASK = "•••"
PFAD = "/admin/meldungen"   # hier stehen die Einzelheiten

ABSTAND_SOFORT = 15 * 60            # höchstens eine eilige Nachricht je Person in dieser Zeit
WIEDER_NACH = 6 * 3600              # war es behoben und tritt wieder auf: frühestens danach erneut nach außen
WARTEN = (60, 300, 900, 3600)       # Pausen nach dem 1. … 4. Fehlversuch; nach dem 5. Ruhe bis zur nächsten Sammelzeit
ERLEDIGT_TAGE = 30                  # so lange bleiben erledigte Meldungen sichtbar
ERLEDIGT_MAX = 200
OFFEN_JE_ART = 50                   # mehr verschiedene offene Meldungen einer Art laufen in eine gemeinsame
WEITERE = "weitere"
ANGABEN_MAX = 50
ANGABE_LAENGE = 200


@dataclass(frozen=True)
class Art:
    """Eine Meldungsart. ``aussen`` ist der einzige Text dieser Art, der LLMitMir verlässt."""

    kennung: str
    eilig: bool
    titel: str
    aussen: str
    ziel: str = ""   # Bereich im Admin, in dem man etwas tun kann


ARTEN: dict[str, Art] = {a.kennung: a for a in (
    Art("anbieter_abgelehnt", True, "Anbieter lehnt den Schlüssel ab",
        "Ein KI-Anbieter lehnt den Zugang ab. Bitte prüfen.", "providers"),
    Art("anbieter_nicht_erreichbar", True, "Anbieter nicht erreichbar",
        "Ein KI-Anbieter ist nicht erreichbar. Bitte prüfen.", "providers"),
    Art("neues_modell", False, "Neues Modell verfügbar",
        "Ein neues Modell ist verfügbar. Bitte prüfen.", "models"),
    Art("modelle_einstufen", False, "Vorhandene Modelle einstufen",
        "Vorhandene Modelle sind noch nicht eingestuft. Bitte prüfen.", "zulassung"),
)}

BETREFF = "LLMitMir: Meldung für Admins"
BETREFF_EILIG = "LLMitMir: dringende Meldung für Admins"
FUSS = "Einzelheiten stehen nur im Admin-Bereich von LLMitMir:"
TEST_BETREFF = "LLMitMir: Testnachricht"
TEST_TEXT = "Das ist eine Testnachricht der Meldestelle. Der Versand funktioniert."


@dataclass(frozen=True)
class Nachricht:
    """Alles, was ein Kanal bekommt. ``kennung`` ist bei einer Wiederholung derselben Nachricht gleich und verrät
    nichts (Hash); Postfächer erkennen daran Doppelte."""

    betreff: str
    text: str
    fuss: str
    link: str
    kennung: str


@dataclass(frozen=True)
class Person:
    id: str
    sprache: str = I18N.BASE


class VersandFehler(Exception):
    """Versand fehlgeschlagen. ``code`` ist ein festes Wort aus ``CODES``, nie der Text des Servers.
    ``alle``: betrifft den ganzen Kanal (Server weg, Anmeldung falsch), nicht nur diese Person."""

    def __init__(self, code: str, alle: bool = True) -> None:
        super().__init__(code)
        self.code = code if code in CODES else "unbekannt"
        self.alle = alle


CODES = ("anmeldung", "verbindung", "zertifikat", "verschluesselung", "absender", "empfaenger", "server", "geraet",
         "unbekannt")


class Kanal(Protocol):
    """Ein Weg nach außen. Kennt weder Meldungen noch deren Angaben."""

    name: str

    def aktiv(self) -> bool: ...

    async def ziele(self, personen: list[Person]) -> dict[str, Any]:
        """Person -> Adresse oder Gerät; wer keins hat, fehlt."""
        ...

    async def senden(self, ziel: Any, nachricht: Nachricht) -> None:
        """Eine Nachricht verschicken, sonst ``VersandFehler``."""
        ...


# ---------------------------------------------------------------------------------------------------------------------
# Texte nach außen


def nachricht(arten: Iterable[str], eilig: bool, sprache: str, basis: str, kennung: str) -> Nachricht:
    """Die Nachricht nach außen – bewusst nur aus Kennungen: Hier kommt keine Meldung und keine Angabe an."""
    gewaehlt = set(arten)
    saetze = [I18N.t(a.aussen, sprache) for k, a in ARTEN.items() if k in gewaehlt]
    return Nachricht(I18N.t(BETREFF_EILIG if eilig else BETREFF, sprache), "\n".join(saetze), I18N.t(FUSS, sprache),
                     link(basis), kennung)


def testnachricht(sprache: str, basis: str) -> Nachricht:
    return Nachricht(I18N.t(TEST_BETREFF, sprache), I18N.t(TEST_TEXT, sprache), I18N.t(FUSS, sprache), link(basis),
                     secrets.token_hex(16))


def link(basis: str) -> str:
    return f"{basis.rstrip('/')}{PFAD}" if basis else ""


# ---------------------------------------------------------------------------------------------------------------------
# Einstellungen (Admin)

VERSCHLUESSELUNG = ("starttls", "tls", "keine")
_ADRESSE = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?")
_HOST = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?")
_ZEIT = re.compile(r"([01]\d|2[0-3]):[0-5]\d")


def standard() -> dict:
    return {"email": {"an": False, "host": "", "port": 587, "verschluesselung": "starttls", "absender": "",
                      "benutzer": "", "passwort": ""},
            "push": False, "basis": "", "uhrzeit": "08:00", "empfaenger": {}}


def einstellungen(cfg: dict | None) -> dict:
    """Gespeicherte Einstellungen (mit Passwort – nur für den Versand)."""
    out = standard()
    roh = (cfg or {}).get(STORE_KEY)
    if isinstance(roh, dict):
        out.update({k: v for k, v in roh.items() if k in out and k != "email"})
        if isinstance(roh.get("email"), dict):
            out["email"].update({k: v for k, v in roh["email"].items() if k in out["email"]})
    return out


def einstellungen_ansicht(cfg: dict | None) -> dict:
    """Für die Oberfläche: das Passwort nur als „•••“."""
    e = einstellungen(cfg)
    e["email"] = {**e["email"], "passwort": MASK if e["email"]["passwort"] else ""}
    return e


def _adresse(wert: Any, was: str) -> str:
    v = str(wert or "").strip()
    if v and (not _ADRESSE.fullmatch(v) or ".." in v):
        raise ValueError(f"{was}: Das ist keine gültige E-Mail-Adresse.")
    return v


def basisadresse(wert: Any) -> str:
    v = str(wert or "").strip().rstrip("/")
    if not v:
        return ""
    try:
        u = urlsplit(v)
        ok = u.scheme in ("http", "https") and bool(u.hostname) and (u.port is None or u.port > 0)
    except ValueError:
        ok = False
    if not ok or re.search(r"\s", v) or u.username is not None or u.password is not None or "?" in v or "#" in v:
        raise ValueError("Die Basisadresse muss mit http:// oder https:// beginnen und darf weder Zugangsdaten noch "
                         "Parameter enthalten.")
    return v


def einstellungen_pruefen(neu: Any, alt: dict, admins: Iterable[str]) -> dict:
    """Eingabe eines Admins prüfen. ``passwort`` „•••“ behält das gespeicherte – aber nur für denselben Server,
    denselben Benutzer und dieselbe Verschlüsselung, sonst ginge es an einen anderen Server."""
    if not isinstance(neu, dict) or not isinstance(neu.get("email"), dict):
        raise ValueError("Meldestelle: ungültige Einstellungen.")
    e, a = neu["email"], alt["email"]
    host = str(e.get("host") or "").strip()
    if host and (not _HOST.fullmatch(host) or ".." in host):
        raise ValueError("Der Mailserver ist nur ein Name wie mail.example.org, ohne Port und ohne https://.")
    try:
        port = int(587 if e.get("port") in (None, "") else e["port"])
    except (TypeError, ValueError):
        port = 0
    if not 1 <= port <= 65535:
        raise ValueError("Der Port muss zwischen 1 und 65535 liegen.")
    vs = e.get("verschluesselung")
    if vs not in VERSCHLUESSELUNG:
        raise ValueError("Unbekannte Verschlüsselung.")
    benutzer = str(e.get("benutzer") or "").strip()[:320]
    passwort = str(e.get("passwort") or "")[:1000]
    if passwort == MASK:
        passwort = a["passwort"]
        if passwort and benutzer and (host, port, vs, benutzer) != (a["host"], a["port"], a["verschluesselung"], a["benutzer"]):
            raise ValueError("Bitte das Passwort neu eingeben: Server, Port, Verschlüsselung oder Benutzer haben sich geändert.")
    if not benutzer:
        passwort = ""   # ohne Anmeldung kein Passwort aufbewahren
    if vs == "keine" and benutzer:
        raise ValueError("Ohne Verschlüsselung ist keine Anmeldung möglich – das Passwort ginge lesbar durchs Netz.")
    absender = _adresse(e.get("absender"), "Absender")
    erlaubt = set(admins)
    roh = neu.get("empfaenger")
    empfaenger = {str(uid): adr for uid, w in (roh.items() if isinstance(roh, dict) else ())
                  if str(uid) in erlaubt and (adr := _adresse(w, "Empfänger"))}
    if absender and absender.casefold() in {x.casefold() for x in empfaenger.values()}:
        raise ValueError("Der Absender darf nicht zugleich Empfänger sein – bitte ein Funktionspostfach verwenden, "
                         "kein persönliches Konto.")
    uhrzeit = str(neu.get("uhrzeit") or "")
    if not _ZEIT.fullmatch(uhrzeit):
        raise ValueError("Die Uhrzeit muss die Form 08:00 haben.")
    out = {"email": {"an": e.get("an") is True, "host": host, "port": port, "verschluesselung": vs, "absender": absender,
                     "benutzer": benutzer, "passwort": passwort},
           "push": neu.get("push") is True, "basis": basisadresse(neu.get("basis")), "uhrzeit": uhrzeit,
           "empfaenger": empfaenger}
    if out["email"]["an"] and not (host and absender and out["basis"] and empfaenger):
        raise ValueError("Zum Einschalten fehlen noch Angaben: Mailserver, Absender, Basisadresse und mindestens ein "
                         "Empfänger.")
    if out["email"]["an"] and benutzer and not passwort:
        raise ValueError("Zum Einschalten fehlt das Passwort des Absenders.")
    return out


def geaenderte_felder(alt: dict, neu: dict) -> list[str]:
    """Namen der geänderten Einstellungen fürs Zugriffsprotokoll – nie Werte."""
    out = [f"email.{k}" for k in alt["email"] if alt["email"][k] != neu["email"][k]]
    return out + [k for k in alt if k != "email" and alt[k] != neu[k]]


# ---------------------------------------------------------------------------------------------------------------------
# Stand


def stand_laden(roh: Any) -> dict:
    """Gespeicherten Stand prüfen. Meldungen unbekannter Art (ältere oder neuere Version) bleiben liegen, zählen aber
    nicht und gehen nie nach außen."""
    roh = roh if isinstance(roh, dict) else {}
    meldungen = []
    for m in roh.get("meldungen") or []:
        if not isinstance(m, dict) or not m.get("id") or not m.get("art"):
            continue
        meldungen.append({"id": str(m["id"]), "art": str(m["art"]), "schluessel": str(m.get("schluessel") or ""),
                          "angaben": [str(x) for x in m.get("angaben") or []], "mehr": int(m.get("mehr") or 0),
                          "erst": float(m.get("erst") or 0), "letzt": float(m.get("letzt") or 0),
                          "anzahl": int(m.get("anzahl") or 1), "runde": int(m.get("runde") or 0),
                          "behoben": float(m.get("behoben") or 0), "erledigt": float(m.get("erledigt") or 0),
                          "erledigt_von": str(m.get("erledigt_von") or ""),
                          "raus": {str(k): dict(v) for k, v in (m.get("raus") or {}).items() if isinstance(v, dict)}})
    versand = {str(k): {str(p): dict(z) for p, z in v.items() if isinstance(z, dict)}
               for k, v in (roh.get("versand") or {}).items() if isinstance(v, dict)}
    return {"kennung": str(roh.get("kennung") or secrets.token_hex(16)), "meldungen": meldungen, "versand": versand}


def _angaben(werte: Iterable[Any]) -> list[str]:
    return list(dict.fromkeys(x for w in werte if (x := " ".join(str(w or "").split())[:ANGABE_LAENGE])))


class Meldestelle:
    """Nimmt Meldungen an, hält ihren Stand und verschickt sie. Alles von außen kommt als Funktion herein:

    ``speichern()`` schreibt ``stand`` sofort, ``einstellungen()`` liefert ``einstellungen(cfg)``, ``admins()`` die
    heutigen Admins, ``jetzt()`` die Ortszeit mit Zeitzone. ``geaendert()`` meldet der Oberfläche einen neuen Stand,
    ``anstossen()`` lässt ``versenden()`` im Hintergrund laufen.
    """

    def __init__(self, *, speichern: Callable[[], Awaitable[None]], einstellungen: Callable[[], dict],
                 admins: Callable[[], Awaitable[list[Person]]], jetzt: Callable[[], datetime],
                 kanaele: Iterable[Kanal] = (), geaendert: Callable[[], None] = lambda: None,
                 anstossen: Callable[[], None] = lambda: None) -> None:
        self.stand = stand_laden(None)
        self.kanaele: list[Kanal] = list(kanaele)
        self._speichern, self._einstellungen, self._admins, self._jetzt = speichern, einstellungen, admins, jetzt
        self._geaendert, self._anstossen = geaendert, anstossen
        self._lock = asyncio.Lock()

    def laden(self, roh: Any) -> None:
        self.stand = stand_laden(roh)

    # ------------------------------------------------------------------ Meldungen
    def offene(self) -> list[dict]:
        return [m for m in self.stand["meldungen"] if not m["erledigt"] and m["art"] in ARTEN]

    async def melden(self, art: str, schluessel: str = "", angaben: Iterable[Any] = ()) -> None:
        """Etwas melden. Gleiches (Art und Schlüssel) wird in der offenen Meldung zusammengefasst."""
        if art not in ARTEN:
            raise ValueError(f"unbekannte Meldungsart {art}")
        ts = self._jetzt().timestamp()
        schluessel, neu = str(schluessel)[:ANGABE_LAENGE], _angaben(angaben)
        gleiche = [m for m in self.offene() if m["art"] == art]
        m = next((x for x in gleiche if x["schluessel"] == schluessel), None)
        if m is None and len(gleiche) >= OFFEN_JE_ART:
            schluessel = WEITERE
            m = next((x for x in gleiche if x["schluessel"] == WEITERE), None)
        if m is None:
            m = {"id": secrets.token_hex(8), "art": art, "schluessel": schluessel, "angaben": [], "mehr": 0, "erst": ts,
                 "letzt": ts, "anzahl": 0, "runde": 0, "behoben": 0.0, "erledigt": 0.0, "erledigt_von": "", "raus": {}}
            self.stand["meldungen"].append(m)
        frisch = [x for x in neu if x not in m["angaben"]]
        zuletzt_raus = max((t for k in m["raus"].values() for t in k.values()), default=0)
        # Noch einmal nach außen: Gesammeltes, wenn wirklich etwas dazukam; Eiliges nur, wenn es zwischendurch gut war
        if m["anzahl"] and ((not ARTEN[art].eilig and frisch) or (m["behoben"] and ts - zuletzt_raus >= WIEDER_NACH)):
            m["raus"], m["runde"] = {}, m["runde"] + 1
        platz = ANGABEN_MAX - len(m["angaben"])
        m["angaben"] += frisch[:platz]
        m["mehr"] += len(frisch[platz:])
        m["anzahl"] += 1
        m["letzt"], m["behoben"] = ts, 0.0
        await self._sichern()
        self._anstossen()

    async def behoben(self, arten: Iterable[str], schluessel: str = "") -> None:
        """Die Ursache ist weg. Die Meldung bleibt offen, bis ein Admin sie erledigt, geht aber nicht mehr hinaus."""
        arten = set(arten)
        treffer = [m for m in self.offene() if m["art"] in arten and m["schluessel"] == schluessel and not m["behoben"]]
        for m in treffer:
            m["behoben"] = self._jetzt().timestamp()
        if treffer:
            await self._sichern()

    async def erledigen(self, meldung: str, person: str, erledigt: bool = True) -> dict:
        """Meldung für alle Admins abhaken oder (Versehen) wieder öffnen."""
        m = next((x for x in self.stand["meldungen"] if x["id"] == meldung and x["art"] in ARTEN), None)
        if m is None:
            raise ValueError("Diese Meldung gibt es nicht mehr.")
        if not erledigt and m["erledigt"] and any(
                x["art"] == m["art"] and x["schluessel"] == m["schluessel"] for x in self.offene()):
            raise ValueError("Dazu gibt es schon eine neuere offene Meldung.")
        if bool(m["erledigt"]) != erledigt:
            m["erledigt"] = self._jetzt().timestamp() if erledigt else 0.0
            m["erledigt_von"] = person if erledigt else ""
            await self._sichern()
        return m

    async def _sichern(self) -> None:
        """Aufräumen, speichern, Oberfläche benachrichtigen. Ein Schreibfehler darf den Auslöser nicht aufhalten."""
        grenze = self._jetzt().timestamp() - ERLEDIGT_TAGE * 86400
        fertig = sorted((m for m in self.stand["meldungen"] if m["erledigt"] > grenze), key=lambda m: -m["erledigt"])
        behalten = {m["id"] for m in fertig[:ERLEDIGT_MAX]}
        self.stand["meldungen"] = [m for m in self.stand["meldungen"] if not m["erledigt"] or m["id"] in behalten]
        try:
            await self._speichern()
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Stand der Meldestelle nicht gespeichert")
        self._geaendert()

    # ------------------------------------------------------------------ Ansichten
    def stoerungen(self) -> list[dict]:
        """Kanäle, deren Versand gerade nicht klappt: Grund, Zahl der betroffenen Personen, nächster Versuch."""
        out = []
        for k in self.kanaele:
            if not k.aktiv():
                continue
            schlecht = [z for z in self.stand["versand"].get(k.name, {}).values() if z.get("fehler")]
            if schlecht:
                z = max(schlecht, key=lambda x: x.get("seit") or 0)
                out.append({"kanal": k.name, "code": z["fehler"], "seit": min(x.get("seit") or 0 for x in schlecht),
                            "personen": len(schlecht), "naechster": min(x.get("naechster") or 0 for x in schlecht),
                            "ruht": all(x.get("ruht") for x in schlecht)})
        return out

    def kurz(self) -> dict:
        """Für die Navigation: Zahl der offenen Meldungen und ob der Versand gestört ist."""
        return {"offen": len(self.offene()), "stoerung": bool(self.stoerungen())}

    def ansicht(self) -> list[dict]:
        """Alle Meldungen für den Admin-Bereich: offene zuerst (eilige oben), dann erledigte, jeweils neueste zuerst."""
        out = [{**{k: m[k] for k in ("id", "art", "angaben", "mehr", "erst", "letzt", "anzahl", "behoben", "erledigt",
                                     "erledigt_von")},
                "titel": ARTEN[m["art"]].titel, "eilig": ARTEN[m["art"]].eilig, "ziel": ARTEN[m["art"]].ziel}
               for m in self.stand["meldungen"] if m["art"] in ARTEN]
        return sorted(out, key=lambda m: (bool(m["erledigt"]), not m["erledigt"] and not m["eilig"],
                                          -(m["erledigt"] or m["letzt"])))

    # ------------------------------------------------------------------ Versand
    async def versenden(self) -> None:
        """Verschicken, was fällig ist. Läuft jede Minute und nach jeder neuen Meldung; nie zweimal gleichzeitig."""
        async with self._lock:
            aktiv = [k for k in self.kanaele if k.aktiv()]
            if not aktiv:
                return
            personen = await self._admins()
            for kanal in aktiv:
                try:
                    await self._kanal(kanal, personen)
                except Exception as e:  # noqa: BLE001 - ein Kanal hält die anderen nicht auf
                    _LOGGER.warning("Meldestelle: Kanal %s fehlgeschlagen (%s)", kanal.name, type(e).__name__)

    def _sammelzeit(self, jetzt: datetime) -> datetime:
        std, minute = (int(x) for x in self._einstellungen()["uhrzeit"].split(":"))
        return jetzt.replace(hour=std, minute=minute, second=0, microsecond=0)

    async def _kanal(self, kanal: Kanal, personen: list[Person]) -> None:
        jetzt = self._jetzt()
        ts, heute, faellig = jetzt.timestamp(), jetzt.date().isoformat(), jetzt >= self._sammelzeit(jetzt)
        zustand = self.stand["versand"].setdefault(kanal.name, {})
        ziele = await kanal.ziele(personen)
        for uid in [u for u in zustand if u not in ziele]:   # kein Admin mehr oder Adresse entfernt
            del zustand[uid]
        sprache = {p.id: p.sprache for p in personen}
        ausfall: VersandFehler | None = None
        for uid, ziel in ziele.items():
            if uid not in zustand:   # neu dabei: die heutige Sammelzeit ist vorbei, die nächste ist morgen
                zustand[uid] = {"gesammelt": heute if faellig else ""}
                await self._sichern()
            z = zustand[uid]
            if (z.get("naechster") or 0) > ts:
                continue
            offen = [m for m in self.offene() if not m["behoben"] and uid not in m["raus"].get(kanal.name, {})]
            eilig = [m for m in offen if ARTEN[m["art"]].eilig]
            sammeln = faellig and z.get("gesammelt") != heute
            if sammeln:
                auswahl = offen
            elif eilig and ts - (z.get("sofort") or 0) >= ABSTAND_SOFORT:
                auswahl = eilig
            else:
                auswahl = []
            if not auswahl:
                if sammeln or z.get("fehler"):   # nichts mehr zu verschicken: auch keine Störung mehr
                    zustand[uid] = {"gesammelt": heute if sammeln else z.get("gesammelt", ""), "sofort": z.get("sofort") or 0}
                    await self._sichern()
                continue
            runden = {m["id"]: m["runde"] for m in auswahl}
            if ausfall is None:
                n = nachricht([m["art"] for m in auswahl], bool(eilig), sprache.get(uid, I18N.BASE),
                              self._einstellungen()["basis"], self._kennung(kanal.name, uid, runden))
                fehler = await self._senden(kanal, ziel, n)
                if fehler is not None and fehler.alle:
                    ausfall = fehler   # die anderen gar nicht erst versuchen
            else:
                fehler = ausfall
            if fehler is not None:
                self._fehlversuch(z, fehler, jetzt)
            else:
                for m in auswahl:
                    if m["runde"] == runden[m["id"]]:   # während des Versands kam nichts Neues dazu
                        m["raus"].setdefault(kanal.name, {})[uid] = ts
                zustand[uid] = {"gesammelt": heute if sammeln else z.get("gesammelt", ""),
                                "sofort": ts if eilig else z.get("sofort") or 0, "ok": ts}
            await self._sichern()   # nach jeder Nachricht: ein Neustart verschickt nichts doppelt

    @staticmethod
    async def _senden(kanal: Kanal, ziel: Any, n: Nachricht) -> VersandFehler | None:
        try:
            await kanal.senden(ziel, n)
        except VersandFehler as e:
            _LOGGER.warning("Meldestelle: Versand über %s fehlgeschlagen (%s)", kanal.name, e.code)
            return e
        except Exception as e:  # noqa: BLE001 - der Text könnte Adressen enthalten, deshalb nur die Art
            _LOGGER.warning("Meldestelle: Versand über %s fehlgeschlagen (%s)", kanal.name, type(e).__name__)
            return VersandFehler("unbekannt", alle=False)
        return None

    def _fehlversuch(self, z: dict, fehler: VersandFehler, jetzt: datetime) -> None:
        versuche = (z.get("versuche") or 0) + 1
        ts = jetzt.timestamp()
        z.update(fehler=fehler.code, seit=z.get("seit") or ts, ruht=versuche > len(WARTEN))
        if z["ruht"]:
            naechste = self._sammelzeit(jetzt)
            if naechste <= jetzt:
                naechste = self._sammelzeit(jetzt + timedelta(days=1))
            z.update(versuche=0, naechster=naechste.timestamp())
        else:
            z.update(versuche=versuche, naechster=ts + WARTEN[versuche - 1])

    def _kennung(self, kanal: str, uid: str, runden: dict[str, int]) -> str:
        teile = [self.stand["kennung"], kanal, uid, *(f"{k}:{r}" for k, r in sorted(runden.items()))]
        return hashlib.sha256("|".join(teile).encode()).hexdigest()[:32]

    async def neu_versuchen(self) -> None:
        """Einstellungen geändert oder Test gelungen: Wartezeiten nach Fehlern verfallen, Störungen auch."""
        for personen in self.stand["versand"].values():
            for z in personen.values():
                for k in ("fehler", "seit", "ruht", "versuche", "naechster"):
                    z.pop(k, None)
        await self._sichern()
        self._anstossen()

    async def testen(self, kanal: str, person: Person) -> dict:
        """Testnachricht an eine Person, auch wenn der Kanal noch aus ist. Rückgabe nur ``ok`` und ``code``."""
        k = next((x for x in self.kanaele if x.name == kanal), None)
        if k is None:
            raise ValueError("Diesen Kanal gibt es nicht.")
        async with self._lock:
            ziel = (await k.ziele([person])).get(person.id)
            if ziel is None:
                raise ValueError("Für dich ist noch kein Empfänger eingetragen und gespeichert.")
            fehler = await self._senden(k, ziel, testnachricht(person.sprache, self._einstellungen()["basis"]))
        if fehler is None:
            await self.neu_versuchen()
        return {"ok": fehler is None, "code": fehler.code if fehler else ""}
