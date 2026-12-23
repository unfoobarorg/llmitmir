"""Pflege der Gruppen-Policy (policyadmin.py, KI-Strategie P0.22) – ohne Home Assistant."""
from __future__ import annotations

import copy
import re

import pytest
from _lm import BASE, load

PA = load("policyadmin")
GP = load("gruppenpolicy")
RE = load("rechte")
ORG = load("org")

PEOPLE = {"tm1", "tm3", "tla", "gl1", "solo"}
KATALOG = [{"key": "llama", "name": "Llama"}, {"key": "qwen", "name": "Qwen"}]
GRUPPEN = {"web": {"label": "Websuche & Abrufen", "icon": "mdi:web"}, "mail": {"label": "E-Mail"}}


def _org():
    return ORG.clean({"enabled": True, "units": {
        "g": {"name": "Gruppe Technik", "level": "group", "leads": [{"user_id": "gl1"}]},
        "a": {"name": "Team Netz", "level": "team", "parent": "g", "leads": [{"user_id": "tla"}], "members": ["tm1"]},
        "b": {"name": "Team Server", "level": "team", "parent": "g", "members": ["tm3"]}}}, PEOPLE)


def _cfg(aktiv=True, standard=None, gruppen=None, rechte=None, **mehr):
    return {"org": _org(), "governance": {"rechte": rechte or {}, "modellzulassung": {"aktiv": False}, "gruppenpolicy": {
        "aktiv": aktiv, "standard": standard or {}, "gruppen": gruppen or {}, **mehr}}}


# --- Ansicht -----------------------------------------------------------------------------------------------------------

def test_ansicht_ohne_einstellungen_ist_aus_und_leer():
    v = PA.ansicht({}, [], {})
    assert v["aktiv"] is False and v["beschaedigt"] is False and v["org_aktiv"] is False
    assert v["standard"] == GP.leer() and v["einheiten"] == [] and v["verwaist"] == []


def test_ansicht_zeigt_einheiten_auswahl_und_verwaiste_policies():
    v = PA.ansicht(_cfg(gruppen={"a": {"modelle": ["llama"]}, "weg": {"domains": ["x.de"], "lebensdauer_tage": 5}}),
                   KATALOG, GRUPPEN)
    e = {x["id"]: x for x in v["einheiten"]}
    assert e["a"]["name"] == "Team Netz" and e["a"]["ueber"] == "g" and e["a"]["mitglieder"] == 1
    assert e["a"]["policy"]["modelle"] == ["llama"] and e["b"]["policy"] is None and e["g"]["ueber"] is None
    assert v["verwaist"] == [{"id": "weg", "felder": ["domains", "lebensdauer_tage"]}]
    assert v["modelle"][0] == {"key": "llama", "name": "Llama"}
    assert v["werkzeuggruppen"][0] == {"id": "web", "label": "Websuche & Abrufen"}
    assert v["grenzen"]["lebensdauer_tage"] == [1, 3650]


def test_beschaedigte_policy_wird_gemeldet_auch_wenn_sie_aus_ist():
    for aktiv in (True, False):
        cfg = _cfg(aktiv=aktiv, standard={"lebensdauer_tage": "viel"})
        assert PA.beschaedigt(cfg) and PA.ansicht(cfg, [], {})["beschaedigt"] is True
    assert not PA.beschaedigt(_cfg()) and not PA.beschaedigt({}) and not PA.beschaedigt(None)
    assert PA.beschaedigt({"governance": {"gruppenpolicy": "kaputt"}})


def test_gesetzt_unterscheidet_keine_vorgabe_und_nichts_erlaubt():
    assert PA.gesetzt(GP.leer()) == []
    assert PA.gesetzt(GP.leer() | {"modelle": [], "nur_lesen": ["mail"]}) == ["modelle", "nur_lesen"]


# --- Ändern ------------------------------------------------------------------------------------------------------------

def test_speichern_setzt_nur_das_ziel():
    cfg = _cfg(standard={"lebensdauer_tage": 30}, gruppen={"b": {"max_modellaufrufe": 9}},
               ausnahmen={"p1": {"werte": {"modelle": ["x"]}, "admin": "adm", "grund": "Test", "am": 1.0}})
    vorher = copy.deepcopy(cfg)
    neu = PA.speichern(cfg, "einheit:a", {"modelle": ["llama"], "unbekannt": 1})
    assert neu["gruppen"]["a"]["modelle"] == ["llama"] and "unbekannt" not in neu["gruppen"]["a"]
    assert neu["gruppen"]["b"]["max_modellaufrufe"] == 9 and neu["standard"]["lebensdauer_tage"] == 30
    assert neu["aktiv"] is True and "p1" in neu["ausnahmen"]
    assert cfg == vorher                                    # Eingabe bleibt unverändert
    assert PA.speichern(cfg, "standard", None)["standard"] == GP.leer()


def test_speichern_prueft_ziel_einheit_und_werte_mit_lesbarem_namen():
    for ziel in ("", "einheit:", "projekt:p1", "a"):
        with pytest.raises(ValueError, match="unbekanntes Ziel"):
            PA.speichern(_cfg(), ziel, {})
    with pytest.raises(ValueError, match="gibt es nicht mehr"):
        PA.speichern(_cfg(), "einheit:weg", {})
    with pytest.raises(ValueError, match="^Lebensdauer von Chats: zwischen 1 und 3650"):
        PA.speichern(_cfg(), "standard", {"lebensdauer_tage": 0})
    with pytest.raises(ValueError, match="^Erlaubte Ziel-Domains: „https://x.de“"):
        PA.speichern(_cfg(), "standard", {"domains": ["https://x.de"]})
    with pytest.raises(ValueError, match="ungültige Vorgaben"):
        PA.speichern(_cfg(), "standard", ["modelle"])


def test_policy_einer_geloeschten_einheit_laesst_sich_entfernen():
    cfg = _cfg(gruppen={"weg": {"modelle": ["x"]}, "a": {"modelle": ["y"]}})
    neu = PA.speichern(cfg, "einheit:weg", None)
    assert set(neu["gruppen"]) == {"a"}
    assert "die Policy einer gelöschten Einheit entfernen" in PA.rueckfragen(cfg, "einheit:weg", neu)


def test_geaendert():
    cfg = _cfg(standard={"lebensdauer_tage": 30})
    assert not PA.geaendert(cfg, PA.speichern(cfg, "standard", {"lebensdauer_tage": 30}))
    assert PA.geaendert(cfg, PA.speichern(cfg, "standard", {"lebensdauer_tage": 31}))
    assert PA.geaendert(cfg, PA.schalten(cfg, False))


def test_schalten_laesst_vorgaben_stehen():
    cfg = _cfg(aktiv=False, standard={"lebensdauer_tage": 30}, gruppen={"a": {"modelle": ["x"]}})
    neu = PA.schalten(cfg, True)
    assert neu["aktiv"] is True and neu["standard"]["lebensdauer_tage"] == 30 and "a" in neu["gruppen"]
    ziel = PA.mit_einstellungen(cfg, neu)
    assert RE.aktiv(ziel) and not RE.aktiv(cfg)
    assert ziel["governance"]["modellzulassung"] == {"aktiv": False}


# --- Rückfragen --------------------------------------------------------------------------------------------------------

def _fragen(cfg, ziel, policy, personen=("solo",)):
    return PA.rueckfragen(cfg, ziel, PA.speichern(cfg, ziel, policy), personen)


def test_verschaerfen_fragt_nicht_lockern_schon():
    cfg = _cfg(gruppen={"a": {"modelle": ["x", "y"], "lebensdauer_tage": 30}})
    assert _fragen(cfg, "einheit:a", {"modelle": ["x"], "lebensdauer_tage": 7}) == []
    assert _fragen(cfg, "einheit:a", {"modelle": ["x", "y", "z"], "lebensdauer_tage": 60}) == \
        ["Vorgaben lockern (Erlaubte Modelle, Lebensdauer von Chats)"]


def test_bei_ausgeschalteter_policy_lockert_nichts():
    cfg = _cfg(aktiv=False, gruppen={"a": {"modelle": ["x"]}})
    assert _fragen(cfg, "einheit:a", {}) == []
    assert _fragen(cfg, "einheit:a", None) == ["die Policy von „Team Netz“ entfernen"]   # Löschen fragt immer


def test_erste_policy_einer_einheit_kann_die_strengere_standard_policy_verdraengen():
    cfg = _cfg(standard={"lebensdauer_tage": 7})
    assert GP.wirksam(cfg, "tm1").get("lebensdauer_tage") == 7
    assert _fragen(cfg, "einheit:a", {"modelle": ["x"]}) == ["Vorgaben lockern (Lebensdauer von Chats)"]
    assert _fragen(cfg, "einheit:a", {"modelle": ["x"], "lebensdauer_tage": 7}) == []


def test_lockern_ohne_mitglieder_faellt_auch_auf():
    cfg = _cfg(gruppen={"a": {"nur_lesen": ["mail"]}})
    cfg["org"] = ORG.clean({"enabled": True, "units": {"a": {"name": "Leer", "level": "team"}}}, set())
    assert _fragen(cfg, "einheit:a", {}, ()) == ["Vorgaben lockern (Nur lesen)"]


def test_beschaedigte_policy_ersetzen_fragt():
    cfg = _cfg(aktiv=False, standard={"lebensdauer_tage": "viel"})
    assert PA.ERSETZEN in _fragen(cfg, "standard", {})


def test_folgen_nennen_erweitert_datenklasse_und_bestand_ohne_namen():
    cfg = _cfg(aktiv=False, rechte={"personen": {"tm1": ["erweitert"]}})
    cfg["connectors"] = [{"id": "k1", "datenklasse": None}, {"id": "k2", "datenklasse": "intern"}]
    metas = [{"credentials": {"1": {}, "2": {"connector_id": "k1"}, "3": {"datenklasse": "oeffentlich"}},
              "projects": {"p": {}, "q": {"datenklasse": "intern"}}}, {}]
    bestand = PA.ohne_klasse(cfg, metas)
    assert bestand == {"konnektoren": 1, "zugaenge": 1, "projekte": 1}
    text = "\n".join(PA.folgen(cfg, ["tm1", "tm3", "solo"], "solo", bestand))
    assert "für 2 von 3 Personen" in text and "Das gilt auch für dich" in text
    assert "nur noch mit Datenklasse" in text and "Heute ohne Datenklasse: Projekte 1, eigene Zugänge 1, Konnektoren 1" in text
    assert "Mitbestimmung" in text and "tm3" not in text
    ruhig = PA.folgen(_cfg(rechte={"standard": ["erweitert"]}), ["tm1"], "tm1", PA.ohne_klasse({}, []))
    assert not any("sind danach" in x or "Rechte-Rolle" in x or "Heute ohne" in x or "Achtung" in x or "auch für dich" in x for x in ruhig)


def test_folgen_nennen_die_modellsperre_und_warnen_ohne_lokales_modell():
    leer = PA.ohne_klasse({}, [])
    text = "\n".join(PA.folgen(_cfg(aktiv=False), ["a", "b"], "a", leer))
    # gilt immer, auch ohne Bestand: Später angelegte Projekte ohne Klasse sind ebenfalls „intern“ (E1)
    assert "Ab der Datenklasse „intern“ antworten nur noch lokale Modelle" in text
    assert "Projekte, Zugänge und Konnektoren ohne Datenklasse gelten als „intern“" in text and "Achtung" not in text
    # Die Warnung steht oben
    assert PA.folgen(_cfg(aktiv=False), ["a", "b"], "a", leer, 2)[0].startswith("Achtung: Es gibt kein freigegebenes lokales Modell")
    assert PA.folgen(_cfg(aktiv=False), ["a", "b"], "a", leer, 1)[0].startswith("Achtung: 1 von 2 Personen haben kein nutzbares lokales")


def test_kein_punkt_einer_rueckfrage_enthaelt_das_trennzeichen():
    # configrev.NeedsConfirm verbindet die Punkte mit „; “, das Panel trennt sie dort wieder
    cfg = _cfg(aktiv=False)
    assert not any("; " in x for n in (0, 1, 2) for x in [*PA.AUSSCHALTEN, PA.ERSETZEN, *PA.folgen(cfg, ["a", "b"], "a", {"konnektoren": 1, "zugaenge": 0, "projekte": 0}, n)])


def test_jeder_punkt_beider_rueckfragen_hat_eine_englische_uebersetzung():
    i18n = load("i18n")
    cfg, bestand = _cfg(aktiv=False), {"konnektoren": 12, "zugaenge": 1, "projekte": 0}
    kaputt = {"governance": {"gruppenpolicy": "kaputt"}}
    assert PA.beschaedigt(kaputt)
    punkte = {*PA.AUSSCHALTEN, PA.ERSETZEN, *PA.folgen(kaputt, ["a"], "a", bestand)}
    for n in (0, 1, 3):   # niemand, einige, alle ohne lokales Modell
        punkte.update(PA.folgen(cfg, ["a", "b", "c"], "a", bestand, n, n, 3))
    assert len(punkte) >= 15
    for text in punkte:
        en = i18n.tr(text, "en")
        assert en != text and not re.search(r"[äöüß„]|\b(und|der|die|für|ohne|von|Personen|Konnektoren)\b", en), (text, en)
        assert re.findall(r"\d+", en) == re.findall(r"\d+", text)


# --- Protokoll ---------------------------------------------------------------------------------------------------------

def test_protokoll_nennt_ziel_und_felder_ohne_werte():
    cfg = _cfg(gruppen={"a": {"modelle": ["geheimes-modell"]}})
    alt = GP.einstellungen(cfg)
    e = PA.protokoll(alt, PA.speichern(cfg, "einheit:a", {"modelle": ["anderes"], "domains": ["intern.example.org"]}), "einheit:a")
    assert e == {"target": {"object": "Gruppen-Policy: Einheit a: modelle, domains"}, "outcome": "ok"}
    e = PA.protokoll(alt, PA.speichern(cfg, "einheit:a", None), "einheit:a")
    assert e["target"]["object"] == "Gruppen-Policy: Einheit a: entfernt"
    e = PA.protokoll(alt, PA.speichern(cfg, "einheit:b", {}), "einheit:b")
    assert e["target"]["object"] == "Gruppen-Policy: Einheit b: angelegt"
    e = PA.protokoll(alt, PA.speichern(cfg, "standard", {"max_modellaufrufe": 5}), "standard")
    assert e["target"]["object"] == "Gruppen-Policy: Standard: max_modellaufrufe"
    assert PA.protokoll_schalter(True)["target"]["object"] == "Gruppen-Policy: ein"


# --- Für die Person ----------------------------------------------------------------------------------------------------

def test_meine_ohne_aktive_policy_leer():
    assert PA.meine(_cfg(aktiv=False, standard={"lebensdauer_tage": 7}), "solo", GRUPPEN) == {"aktiv": False, "felder": []}


def test_meine_zeigt_wert_und_herkunft():
    cfg = _cfg(standard={"lebensdauer_tage": 7}, gruppen={"a": {"modelle": ["x", "y"], "nur_lesen": ["mail"]},
                                                          "g": {"modelle": ["x"]}})
    v = PA.meine(cfg, "tm1", GRUPPEN)
    f = {x["feld"]: x for x in v["felder"]}
    assert set(f) == {"modelle", "nur_lesen"}
    assert f["modelle"]["wert"] == ["x"] and f["modelle"]["einheiten"] == ["Team Netz", "Gruppe Technik"]
    assert f["nur_lesen"]["einheiten"] == ["Team Netz"] and f["nur_lesen"]["standard"] is False
    assert v["werkzeuggruppen"]["mail"] == "E-Mail"
    solo = PA.meine(cfg, "solo", GRUPPEN)["felder"]
    assert [(x["feld"], x["standard"], x["einheiten"]) for x in solo] == [("lebensdauer_tage", True, [])]


def test_meine_bei_beschaedigter_policy_nichts_erlaubt():
    v = PA.meine(_cfg(standard={"lebensdauer_tage": "viel"}), "solo", GRUPPEN)
    assert {x["feld"]: x["wert"] for x in v["felder"]} == {"modelle": [], "werkzeuggruppen": [], "domains": []}


# --- Ehrliche Anzeige und Anbindung ------------------------------------------------------------------------------------

def test_wer_die_policy_durchsetzt_traegt_das_feld_ein():
    """Solange kein anderes Modul ``gruppenpolicy.wirksam`` liest, wirkt kein Feld. Schlägt der Test fehl: das Feld, das
    dein Paket durchsetzt, in ``policyadmin.DURCHGESETZT`` eintragen (die Oberfläche zeigt sonst „noch ohne Wirkung“)."""
    nutzer = [p.name for p in BASE.rglob("*.py") if p.name not in ("gruppenpolicy.py", "policyadmin.py")
              and re.search(r"import gruppenpolicy as (\w+)", src := p.read_text(encoding="utf-8"))
              and re.search(rf"\b{re.search(r'import gruppenpolicy as (\w+)', src)[1]}\.wirksam\(", src)]
    assert bool(nutzer) == bool(PA.DURCHGESETZT), nutzer
    assert set(GP.FELDER) >= PA.DURCHGESETZT and set(PA.NAMEN) == set(GP.FELDER)


def test_befehle_zum_pflegen_nur_fuer_admins():
    src = (BASE / "ws_governance.py").read_text(encoding="utf-8")
    for name in ("get", "save", "schalten", "meine"):
        kopf = src[src.index(f'"governance/gruppenpolicy/{name}"'):]
        kopf = kopf[:kopf.index("async def")]
        assert ("admin=True" in kopf) is (name != "meine"), name
