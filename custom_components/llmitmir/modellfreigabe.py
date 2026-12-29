"""Neue Modelle erst nach Freigabe (KI-Strategie E3, ADR-0030) – ohne Home Assistant, unit-getestet.

Gilt nur bei eingeschalteter Gruppen-Policy. Die Zulassungsliste selbst steht in ``modellzulassung.py``; dieses Modul
ergänzt, was die Policy dazu braucht:

- ``sperre``        Ablehnung mit Grund und Eintrag im Zugriffsprotokoll, dazu der Prüfpunkt ``vor_modell``
- ``neue``          gesperrte Modelle, von denen die Admins noch nichts wissen (Meldestelle, Art ``neues_modell``)
- ``koppeln``       einmalig beim Start: Die Policy war schon an, als diese Sperre dazukam
- ``einschalten``   Stand beim Umlegen des Hauptschalters
- ``vorschlag``, ``sammeln``  die gemeinsame Liste zum Einstufen
- ``personen_zuruecksetzen``  alte Personenlisten werden nicht zu einer Freigabe für ein externes Modell

**Keine Fehlmeldungen bei Störungen:** Modelle externer Anbieter verschwinden, wenn der Anbieter hakt, und tauchen wieder
auf. Gemeldet wird deshalb nicht „ist neu in der Liste“, sondern „ist gesperrt und wurde noch nie gemeldet“. Was einmal
gemeldet oder einem Admin vorgelegt wurde, steht dauerhaft in ``gemeldet`` und meldet sich nicht noch einmal.
"""
from __future__ import annotations

import re
from typing import Any, Iterable

from . import audit as AU
from . import datenklasse as DK
from . import modellzulassung as MZ
from . import providers as PV
from .const import GOVERNANCE_KEY

NAME = MZ.PAKET                      # Name der Prüfung (Zugriffsprotokoll)
ART_NEU = "neues_modell"             # Kennungen in meldestelle.ARTEN
ART_BESTAND = "modelle_einstufen"
ZIEL = "zulassung"                   # Bereich im Admin
KEIN_MODELL = "Für die automatische Wahl ist noch kein Modell freigegeben. Ein Admin muss zuerst eines einstufen und freigeben."

# Wer eine Modellfamilie entwickelt – nur als Vorschlag für das Feld „Herkunft“, den ein Admin bestätigt. Die Klasse
# (lokal/extern) wird nie aus dem Namen geraten.
_HERSTELLER = (
    ("mistral", "Mistral AI"), ("mixtral", "Mistral AI"), ("devstral", "Mistral AI"), ("codestral", "Mistral AI"),
    ("qwen", "Alibaba (Qwen)"), ("qwq", "Alibaba (Qwen)"), ("deepseek", "DeepSeek"), ("glm", "Z.ai (Zhipu AI)"),
    ("gemma", "Google"), ("medgemma", "Google"), ("gemini", "Google"), ("llama", "Meta"), ("claude", "Anthropic"),
    ("gpt", "OpenAI"), ("openai", "OpenAI"), ("whisper", "OpenAI"), ("phi", "Microsoft"), ("eurollm", "EuroLLM-Projekt"),
    ("teuken", "OpenGPT-X"), ("apertus", "Swiss AI Initiative"), ("kimi", "Moonshot AI"), ("minimax", "MiniMax"),
)


# ---------------------------------------------------------------------------------------------------------------------
# Sperre


def gesperrt(cfg: dict | None, key: str) -> bool:
    """Sperrt die Gruppen-Policy dieses Modell? Ohne Policy immer ``False``, auch wenn die Zulassungsliste an ist."""
    return DK.policy_aktiv(cfg) and not MZ.zugelassen(cfg, key)


def grund(key: str) -> str:
    return MZ.grund(key) if key else KEIN_MODELL


def sperre(m: Any, user_id: str, key: str, st: Any = None, chat: dict | None = None) -> str | None:
    """Grund, aus dem ``key`` nicht laufen darf, sonst ``None``. Der Versuch steht im Zugriffsprotokoll, ohne Inhalte.

    Für alle Wege neben dem Prüfpunkt ``vor_modell`` (Auswahl, Teilaufgaben, Notfallmodell, einzelne Modellaufrufe)."""
    from . import governance as GV

    if not gesperrt(m.config.data, key):
        return None
    chat = chat or {}
    meta = st.meta if st is not None else {}
    lauf = m.active_run(chat["id"]) if chat.get("id") else None
    agent = AU.agent_info(user_id, chat, (meta.get("tasks") or {}).get(chat.get("task_id") or ""),
                          (meta.get("projects") or {}).get(chat.get("project_id") or ""))
    m.audit.record(AU.EV_RULE, agent, lauf.id if lauf else "", model=key, model_class=m.model_class(key),
                   **GV.protokoll(GV.VOR_MODELL, GV.Entscheidung(GV.GESPERRT, grund(key), pruefung=NAME)))
    return grund(key)


def _vor_modell(lauf: Any, modell: str, nachrichten: list[dict]):
    """Prüfpunkt vor jedem Modellaufruf eines Laufs: greift auch, wenn die Freigabe mitten im Lauf wegfällt."""
    from . import governance as GV

    cfg = lauf.kontext.manager.config.data
    if not isinstance(cfg, dict):
        raise TypeError("Admin-Konfiguration fehlt")   # der Prüfpunkt sperrt dann (fail closed)
    return GV.gesperrt(grund(modell)) if gesperrt(cfg, modell) else None


def governance_anmelden() -> None:
    from . import governance as GV

    GV.anmelden(GV.VOR_MODELL, NAME, _vor_modell, reihenfolge=5, liest_inhalt=False)


# ---------------------------------------------------------------------------------------------------------------------
# Stand: was gemeldet ist, was übergangsweise weiterläuft


def mit_zulassung(cfg: dict | None, mz: dict) -> dict:
    """Eine Kopie von ``cfg`` mit neuer Zulassungsliste (die anderen Pakete unter ``governance`` bleiben)."""
    cfg = dict(cfg or {})
    g = cfg.get(GOVERNANCE_KEY)
    cfg[GOVERNANCE_KEY] = {**(g if isinstance(g, dict) else {}), MZ.PAKET: mz}
    return cfg


def _schluessel(katalog: Iterable[dict]) -> list[str]:
    return list(dict.fromkeys(m["key"] for m in katalog if m.get("key")))


def zu_pruefen(cfg: dict | None, katalog: Iterable[dict]) -> list[str]:
    """Angebotene Modelle, zu denen noch kein Admin etwas entschieden hat (keine Klasse festgelegt)."""
    return [k for k in _schluessel(katalog) if MZ.gesetzte_klasse(cfg, k) is None]


def neue(cfg: dict | None, katalog: Iterable[dict]) -> list[str]:
    """Gesperrte, noch nicht eingestufte Modelle, die den Admins noch nicht gemeldet wurden."""
    if not DK.policy_aktiv(cfg):
        return []
    bekannt = set(MZ.einstellungen(cfg).get(MZ.GEMELDET) or [])
    return [k for k in zu_pruefen(cfg, katalog) if k not in bekannt and not MZ.zugelassen(cfg, k)]


def gemeldet(cfg: dict | None, keys: Iterable[str]) -> dict:
    """Zulassungsliste mit ``keys`` als gemeldet."""
    mz = MZ.einstellungen(cfg)
    mz[MZ.GEMELDET] = MZ.schluessel([*(mz.get(MZ.GEMELDET) or []), *keys])
    return mz


def einschalten(mz: Any, katalog: Iterable[dict]) -> dict:
    """Stand beim Einschalten der Policy: Der Admin hat die Liste gerade gesehen, also ist nichts davon neu, und es gibt
    keinen Übergang."""
    return MZ.clean(mz) | {MZ.GEMELDET: _schluessel(katalog), MZ.UEBERGANG: []}


def koppeln(cfg: dict | None, bestand: Iterable[dict]) -> dict | None:
    """Einmalig beim Start: War die Policy schon an, bevor sie Modelle sperren konnte, laufen die vorhandenen Modelle
    weiter, bis ein Admin entscheidet. Sonst wären alle ohne Hinweis ausgesperrt. Neue Modelle sind trotzdem gesperrt.

    ``bestand``: alle bekannten Modelle, auch gerade nicht angebotene. Rückgabe: neue Zulassungsliste oder ``None``
    (Policy aus oder schon erledigt). War die Liste über den eigenen Schalter an, ändert sich an den Sperren nichts."""
    mz = MZ.einstellungen(cfg)
    if not DK.policy_aktiv(cfg) or MZ.GEMELDET in mz:
        return None
    keys = _schluessel(bestand)
    weiter = [] if mz["aktiv"] else [k for k in keys if not MZ.freigegeben(cfg, k)]
    return mz | {MZ.GEMELDET: MZ.schluessel(keys), MZ.UEBERGANG: MZ.schluessel(weiter)}


def bestand(known: Iterable[dict], ext_models: Iterable[dict]) -> list[dict]:
    """Wie ``modelgroups.catalog``, aber mit Modellen des Hauptanbieters, die gerade fehlen (kurze Störung)."""
    return [{"key": m["id"]} for m in known or [] if m.get("id")] + [{"key": m["key"]} for m in ext_models or []]


def anbieter(key: str) -> str:
    return PV.split(key)[0]


# ---------------------------------------------------------------------------------------------------------------------
# Gemeinsame Liste zum Einstufen


def hersteller(key: str) -> str:
    """Vorschlag für die Herkunft aus der Modellfamilie; leer, wenn die Familie nicht bekannt ist."""
    name = PV.split(key)[1].lower().split("/")[-1]
    for wort in re.findall(r"[a-z]+", name):
        for familie, wer in _HERSTELLER:
            if wort == familie:
                return wer
    return ""


def vorschlag(zeile: dict, haupt: str, betreiber: str) -> dict:
    """Vorbelegung einer Zeile. Was ein Admin schon eingetragen hat, bleibt. ``lokal`` steht nur da, wenn der Anbieter das
    Modell nicht als extern meldet (so rechnet LLMitMir auch ohne Liste); vorausgewählt sind nur lokale Modelle.

    ``haupt``: Name des Hauptanbieters, ``betreiber``: wo ein externes Modell läuft."""
    k = zeile["klasse"] if zeile["klasse"] in (MZ.LOKAL, MZ.EXTERN) else None
    if zeile["anbieter_extern"]:
        k = MZ.EXTERN
    k = k or (MZ.EXTERN if zeile["klasse"] == MZ.UNKLAR else MZ.LOKAL)
    herkunft = zeile["herkunft"] or hersteller(zeile["key"])
    hosting = zeile["hosting"] or (haupt if k == MZ.LOKAL else betreiber if zeile["anbieter_extern"] else "")
    frei = zeile["freigegeben"] or (k == MZ.LOKAL and not zeile["eingetragen"] and not zeile["ausgeschaltet"]
                                    and bool(herkunft and hosting))
    return {"klasse": k, "herkunft": herkunft, "hosting": hosting, "zugelassen": frei}


def ansicht(m: Any) -> dict:
    """Admin-Ansicht der Zulassungsliste mit dem, was die Gruppen-Policy ergänzt."""
    cfg = m.config.data
    v = MZ.ansicht(cfg, m.group_catalog())
    models = cfg.get("models") or {}
    an = models.get("enabled")
    haupt = (cfg.get("provider") or {}).get("name") or "Hauptanbieter"
    for z in v["modelle"]:
        z["uebergang"] = DK.policy_aktiv(cfg) and MZ.im_uebergang(cfg, z["key"]) and not z["freigegeben"]
        # unter „Modelle“ ausgeschaltet: Die Freigabe hier genügt dann nicht
        z["ausgeschaltet"] = bool(an) and z["angeboten"] and not z["billed"] and z["key"] not in an
        z["vorschlag"] = vorschlag(z, haupt, m.external_operator(z["key"]) if PV.is_external(z["key"]) else f"via {haupt}")
    return v | {"policy": DK.policy_aktiv(cfg)}


def sammeln(mz: Any, zeilen: Iterable[dict], wer: str, jetzt: float) -> dict:
    """Mehrere Modelle auf einmal einstufen: alle oder keins. Fehler nennen das Modell."""
    neu = MZ.clean(mz)
    for z in zeilen:
        key = str(z.get("modell") or "")
        werte = {k: z[k] for k in ("klasse", "zugelassen", "herkunft", "hosting") if k in z}
        if werte.get("klasse") not in (MZ.LOKAL, MZ.EXTERN):
            raise ValueError(f"{key}: Bitte „lokal“ oder „extern“ wählen")
        try:
            neu = MZ.setzen(neu, key, werte, PV.is_external(key), wer, jetzt)
        except ValueError as err:
            raise ValueError(f"{key}: {err}") from None
    return neu


def nicht_freigegeben(cfg: dict | None, katalog: Iterable[dict]) -> int:
    """Wie viele angebotene Modelle die Policy sperrt bzw. sperren würde."""
    return sum(1 for k in _schluessel(katalog) if not MZ.freigegeben(cfg, k))


def ohne_lokales(cfg: dict | None, modelle: Iterable[dict], personen: Iterable[str]) -> int:
    """Wie viele Personen bei eingeschalteter Policy kein nutzbares lokales Modell hätten. ``modelle``: chatfähige,
    eingeschaltete Modelle des Hauptanbieters (id, external)."""
    zugriff = (cfg or {}).get("model_access") or {}
    lokal = [x["id"] for x in modelle if MZ.freigegeben(cfg, x["id"])
             and MZ.klasse(cfg, x["id"], bool(x.get("external"))) == MZ.LOKAL]
    return sum(1 for p in personen if not any(zugriff.get(k) is None or p in zugriff[k] for k in lokal))


# ---------------------------------------------------------------------------------------------------------------------
# Personenlisten (``model_access``)


def personen_zuruecksetzen(alt: dict | None, neu: dict | None, katalog: Iterable[dict]) -> list[str]:
    """Modelle, deren Personenliste mit dieser Änderung wegfallen muss.

    ``model_access`` heißt bei lokalen Modellen „nur diese Personen“, bei externen „diese dürfen nach außen“. Bliebe die
    Liste beim Wechsel zu extern oder nach dem Entfernen einer externen Einstufung stehen, hätten Personen ein externes
    Modell, ohne dass es ihnen jemand dafür freigegeben hat. Eine Liste an einem lokalen Modell bleibt: Sie beschränkt nur."""
    if not DK.policy_aktiv(neu):
        return []
    gemeldet_extern = {m["key"]: bool(m.get("external")) for m in katalog}
    a, n = MZ.einstellungen(alt)["modelle"], MZ.einstellungen(neu)["modelle"]

    def extern(modelle: dict, key: str) -> bool:
        k = (modelle.get(key) or {}).get("klasse")
        return gemeldet_extern.get(key, PV.is_external(key)) or (k is not None and MZ.gilt_extern(k))

    out = []
    for key in (neu or {}).get("model_access") or {}:
        if key in a and key not in n:
            weg = extern(a, key)
        else:
            weg = key in n and extern(n, key) and not extern(a, key)
        if weg:
            out.append(key)
    return out
