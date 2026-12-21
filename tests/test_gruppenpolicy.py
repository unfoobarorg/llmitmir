"""Gruppen-Policy (gruppenpolicy.py, KI-Strategie P0.21): Datenmodell und wirksame Policy – ohne Home Assistant."""
from __future__ import annotations

import pytest
from _lm import load

GP = load("gruppenpolicy")
ORG = load("org")

PEOPLE = {"tm1", "tm2", "tm3", "tla", "tlb", "gl1", "solo", "x"}


def _org(enabled=True):
    """Gruppe G mit Team A und Team B; ``solo`` ist in keiner Einheit."""
    return ORG.clean({"enabled": enabled, "units": {
        "g": {"name": "Gruppe Technik", "level": "group", "leads": [{"user_id": "gl1"}]},
        "a": {"name": "Team Netz", "level": "team", "parent": "g", "leads": [{"user_id": "tla"}],
              "members": ["tm1", "tm2"]},
        "b": {"name": "Team Server", "level": "team", "parent": "g", "leads": [{"user_id": "tlb"}],
              "members": ["tm3"]},
    }}, PEOPLE)


def _cfg(gp: dict | None = None, org=None, aktiv=True):
    gp = dict(gp or {})
    gp.setdefault("aktiv", aktiv)
    return {"org": org if org is not None else _org(), "governance": {"gruppenpolicy": gp}}


# --- Hauptschalter (ADR-0023) ------------------------------------------------------------------------------------------

def test_ohne_einstellungen_aus_und_ohne_vorgaben():
    w = GP.wirksam({}, "tm1")
    assert w.aktiv is False
    assert w.policy == GP.leer()
    assert GP.wirksam(None, "tm1").aktiv is False


def test_policy_aus_liefert_heutige_standardwerte_trotz_gruppen():
    cfg = _cfg({"gruppen": {"a": {"modelle": ["m1"], "max_modellaufrufe": 5}}}, aktiv=False)
    w = GP.wirksam(cfg, "tm1", {"id": "p1", "gruppenpolicy": {"modelle": []}})
    assert w.aktiv is False and w.policy == GP.leer()


# --- Gruppen der Person ------------------------------------------------------------------------------------------------

def test_einheiten_der_person_mit_uebergeordneten_und_geleiteten():
    org = _org()
    assert GP.einheiten_der_person(org, "tm1") == ["a", "g"]
    assert GP.einheiten_der_person(org, "tla") == ["a", "g"]
    assert GP.einheiten_der_person(org, "gl1") == ["g"]
    assert GP.einheiten_der_person(org, "solo") == []
    assert GP.einheiten_der_person(_org(enabled=False), "tm1") == []


def test_person_ohne_einheit_bekommt_standard_policy():
    cfg = _cfg({"standard": {"modelle": ["lokal-1"]}, "gruppen": {"a": {"modelle": ["m1"]}}})
    w = GP.wirksam(cfg, "solo")
    assert w.aktiv and w.policy["modelle"] == ["lokal-1"]
    assert w.gruppen == () and w.quellen == {"modelle": ["standard"]}


def test_standard_gilt_nicht_zusaetzlich_fuer_mitglieder_einer_einheit_mit_policy():
    cfg = _cfg({"standard": {"modelle": ["lokal-1"]}, "gruppen": {"a": {"modelle": ["m1"]}}})
    assert GP.wirksam(cfg, "tm1").policy["modelle"] == ["m1"]


def test_einheit_ohne_policy_faellt_unter_standard():
    cfg = _cfg({"standard": {"max_modellaufrufe": 9}, "gruppen": {"a": {"max_modellaufrufe": 3}}})
    assert GP.wirksam(cfg, "tm3").policy["max_modellaufrufe"] == 9      # Team B hat keine Policy, G auch nicht
    assert GP.wirksam(cfg, "tm3").gruppen == ()


def test_organisation_aus_heisst_standard_fuer_alle():
    cfg = _cfg({"standard": {"modelle": ["s"]}, "gruppen": {"a": {"modelle": ["m1"]}}}, org=_org(enabled=False))
    assert GP.wirksam(cfg, "tm1").policy["modelle"] == ["s"]


def test_policy_der_gruppe_gilt_in_den_teams_darunter():
    cfg = _cfg({"gruppen": {"g": {"domains": ["beispiel.de"]}}})
    for p in ("tm1", "tm3", "tla", "gl1"):
        w = GP.wirksam(cfg, p)
        assert w.policy["domains"] == ["beispiel.de"], p
        assert w.quellen["domains"] == ["einheit:g"]


# --- Strengste Regel je Feld (ADR-0025) -----------------------------------------------------------------------------

def test_strengste_regel_feldweise_ueber_team_und_gruppe():
    cfg = _cfg({"gruppen": {
        "a": {"modelle": ["m1", "m2"], "werkzeuggruppen": ["web", "dav"], "nur_lesen": ["dav"],
              "max_freigabe_stunden": 8, "lebensdauer_tage": 90, "max_modellaufrufe": 50},
        "g": {"modelle": ["m2", "m3"], "werkzeuggruppen": ["web", "mail"], "nur_lesen": ["mail"],
              "max_freigabe_stunden": 24, "lebensdauer_tage": 30},
    }})
    w = GP.wirksam(cfg, "tm1")
    assert w.policy == {"modelle": ["m2"], "werkzeuggruppen": ["web"], "nur_lesen": ["dav", "mail"], "domains": None,
                        "max_freigabe_stunden": 8, "lebensdauer_tage": 30, "max_modellaufrufe": 50}
    assert w.gruppen == ("a", "g")
    assert w.quellen["max_freigabe_stunden"] == ["einheit:a"]
    assert w.quellen["lebensdauer_tage"] == ["einheit:g"]
    assert w.quellen["modelle"] == ["einheit:a", "einheit:g"]
    assert "domains" not in w.quellen


def test_leitung_mehrerer_einheiten_strengste_gewinnt():
    org = ORG.clean({"enabled": True, "units": {
        "a": {"name": "A", "level": "team", "leads": [{"user_id": "x"}]},
        "b": {"name": "B", "level": "team", "leads": [{"user_id": "x", "kind": "deputy"}]},
    }}, PEOPLE)
    cfg = _cfg({"gruppen": {"a": {"max_modellaufrufe": 10}, "b": {"max_modellaufrufe": 4}}}, org=org)
    assert GP.wirksam(cfg, "x").policy["max_modellaufrufe"] == 4


def test_strengste_ist_kommutativ_und_keine_vorgabe_verliert():
    a = GP.clean_policy({"modelle": ["m1", "m2"], "max_modellaufrufe": 5})
    b = GP.clean_policy({"werkzeuggruppen": [], "lebensdauer_tage": 7})
    assert GP.strengste(a, b) == GP.strengste(b, a)
    s = GP.strengste(a, b)
    assert s["modelle"] == ["m1", "m2"] and s["werkzeuggruppen"] == [] and s["lebensdauer_tage"] == 7
    assert GP.strengste(GP.leer(), GP.leer()) == GP.leer()


def test_leere_liste_heisst_nichts_erlaubt_nicht_keine_vorgabe():
    cfg = _cfg({"gruppen": {"a": {"werkzeuggruppen": []}, "g": {"werkzeuggruppen": ["web"]}}})
    assert GP.wirksam(cfg, "tm1").policy["werkzeuggruppen"] == []


def test_domains_mit_platzhalter_schneiden():
    a = GP.clean_policy({"domains": ["*.beispiel.de", "andere.org"]})
    b = GP.clean_policy({"domains": ["wiki.beispiel.de", "*.x.beispiel.de", "beispiel.de", "Andere.org."]})
    assert sorted(GP.strengste(a, b)["domains"]) == ["*.x.beispiel.de", "andere.org", "wiki.beispiel.de"]
    assert GP.strengste(a, GP.clean_policy({"domains": ["*.beispiel.de"]}))["domains"] == ["*.beispiel.de"]


def test_domain_erlaubt():
    p = GP.clean_policy({"domains": ["*.beispiel.de", "andere.org"]})
    assert GP.domain_erlaubt(p, "wiki.beispiel.de")
    assert GP.domain_erlaubt(p, "a.b.beispiel.de")
    assert not GP.domain_erlaubt(p, "beispiel.de")          # Platzhalter deckt nur Unterdomains
    assert GP.domain_erlaubt(p, "ANDERE.org.")
    assert not GP.domain_erlaubt(p, "evilandere.org")
    assert not GP.domain_erlaubt(p, "")
    assert GP.domain_erlaubt(GP.leer(), "irgendwas.de")
    assert not GP.domain_erlaubt(GP.clean_policy({"domains": []}), "beispiel.de")


# --- Vererbung: Projekt und Aufgabe verschärfen nur --------------------------------------------------------------------

def test_projekt_und_aufgabe_verschaerfen():
    cfg = _cfg({"gruppen": {"a": {"modelle": ["m1", "m2"], "max_modellaufrufe": 50}}})
    projekt = {"id": "p1", "gruppenpolicy": {"modelle": ["m2"], "nur_lesen": ["dav"]}}
    aufgabe = {"id": "t1", "gruppenpolicy": {"max_modellaufrufe": 5}}
    w = GP.wirksam(cfg, "tm1", projekt, aufgabe)
    assert w.policy["modelle"] == ["m2"] and w.policy["nur_lesen"] == ["dav"] and w.policy["max_modellaufrufe"] == 5
    assert w.quellen["modelle"] == ["einheit:a", "projekt:p1"]
    assert w.quellen["max_modellaufrufe"] == ["aufgabe:t1"]


def test_projekt_kann_nicht_lockern():
    cfg = _cfg({"gruppen": {"a": {"modelle": ["m1"], "domains": ["beispiel.de"], "nur_lesen": ["dav"],
                                  "max_freigabe_stunden": 8}}})
    projekt = {"id": "p1", "gruppenpolicy": {"modelle": ["m1", "m9"], "domains": ["boese.de", "beispiel.de"],
                                             "nur_lesen": [], "max_freigabe_stunden": 168}}
    w = GP.wirksam(cfg, "tm1", projekt, {"id": "t1", "gruppenpolicy": {"max_freigabe_stunden": 1000}})
    assert w.policy["modelle"] == ["m1"]
    assert w.policy["domains"] == ["beispiel.de"]
    assert w.policy["nur_lesen"] == ["dav"]
    assert w.policy["max_freigabe_stunden"] == 8
    assert w.ausnahme is False


def test_unlesbare_verschaerfung_am_projekt_sperrt():
    cfg = _cfg({"gruppen": {"a": {"modelle": ["m1"]}}})
    w = GP.wirksam(cfg, "tm1", {"id": "p1", "gruppenpolicy": {"max_modellaufrufe": "viele"}})
    assert w.policy["modelle"] == [] and w.policy["werkzeuggruppen"] == [] and w.policy["domains"] == []


def test_lockerungen_erkennt_jedes_feld():
    basis = GP.clean_policy({"modelle": ["m1"], "nur_lesen": ["dav"], "max_modellaufrufe": 5, "domains": ["a.de"]})
    assert GP.lockerungen(basis, basis) == []
    assert GP.lockerungen(basis, GP.clean_policy({**basis, "modelle": ["m1"], "max_modellaufrufe": 3})) == []
    neu = GP.clean_policy({"modelle": ["m1", "m2"], "nur_lesen": [], "max_modellaufrufe": 6, "domains": None})
    assert GP.lockerungen(basis, neu) == ["modelle", "domains", "nur_lesen", "max_modellaufrufe"]


# --- Ausnahmen (nur Admin, mit Grund, optional befristet) -------------------------------------------------------------

def test_ausnahme_des_admins_lockert_projekt():
    gp = {"aktiv": True, "gruppen": {"a": {"modelle": ["m1"], "max_modellaufrufe": 10}}}
    neu = GP.ausnahme_setzen(gp, "p1", {"modelle": ["m1", "m9"]}, admin="adm", grund="Pilot", am=100.0)
    cfg = _cfg(neu)
    w = GP.wirksam(cfg, "tm1", {"id": "p1"})
    assert w.policy["modelle"] == ["m1", "m9"] and w.ausnahme is True
    assert w.policy["max_modellaufrufe"] == 10                         # andere Felder unberührt
    assert w.quellen["modelle"] == ["ausnahme:p1"]
    assert GP.wirksam(cfg, "tm1", {"id": "p2"}).policy["modelle"] == ["m1"]   # nur dieses Projekt
    assert GP.wirksam(cfg, "tm1").policy["modelle"] == ["m1"]                 # außerhalb des Projekts nicht


def test_projekt_verschaerft_auch_nach_ausnahme():
    gp = GP.ausnahme_setzen({"aktiv": True, "gruppen": {"a": {"modelle": ["m1"]}}}, "p1", {"modelle": ["m1", "m9"]},
                            admin="adm", grund="Pilot", am=1.0)
    w = GP.wirksam(_cfg(gp), "tm1", {"id": "p1", "gruppenpolicy": {"modelle": ["m9"]}})
    assert w.policy["modelle"] == ["m9"]


def test_ausnahme_befristet():
    gp = GP.ausnahme_setzen({"aktiv": True, "gruppen": {"a": {"max_modellaufrufe": 5}}}, "p1",
                            {"max_modellaufrufe": 500}, admin="adm", grund="Migration", am=100.0, bis=200.0)
    cfg = _cfg(gp)
    assert GP.wirksam(cfg, "tm1", {"id": "p1"}, jetzt=150.0).get("max_modellaufrufe") == 500
    assert GP.wirksam(cfg, "tm1", {"id": "p1"}, jetzt=250.0).get("max_modellaufrufe") == 5
    assert GP.wirksam(cfg, "tm1", {"id": "p1"}).get("max_modellaufrufe") == 5   # ohne Zeit: abgelaufen (fail closed)


def test_ausnahme_braucht_admin_grund_und_felder():
    gp = {"aktiv": True}
    with pytest.raises(ValueError, match="Grund"):
        GP.ausnahme_setzen(gp, "p1", {"modelle": ["m"]}, admin="adm", grund=" ", am=1.0)
    with pytest.raises(ValueError, match="Admin"):
        GP.ausnahme_setzen(gp, "p1", {"modelle": ["m"]}, admin="", grund="x", am=1.0)
    with pytest.raises(ValueError, match="keine Felder"):
        GP.ausnahme_setzen(gp, "p1", {"unbekannt": 1}, admin="adm", grund="x", am=1.0)
    with pytest.raises(ValueError, match="bis"):
        GP.ausnahme_setzen(gp, "p1", {"modelle": ["m"]}, admin="adm", grund="x", am=5.0, bis=5.0)
    with pytest.raises(ValueError, match="Projekts"):
        GP.ausnahme_setzen(gp, "p 1/..", {"modelle": ["m"]}, admin="adm", grund="x", am=1.0)


def test_ausnahme_entfernen_und_protokoll_ohne_werte():
    gp = GP.ausnahme_setzen({"aktiv": True}, "p1", {"domains": ["geheim.example"], "modelle": ["m"]},
                            admin="adm", grund="vertraulicher Grund", am=1.0)
    assert "p1" in gp["ausnahmen"]
    assert GP.ausnahme_entfernen(gp, "p1")["ausnahmen"] == {}
    eintrag = GP.protokoll_ausnahme("p1", ["domains", "modelle"])
    text = str(eintrag)
    assert "modelle, domains" in text and "geheim" not in text and "vertraulich" not in text
    assert "entfernt" in str(GP.protokoll_ausnahme("p1", [], entfernt=True))


# --- Prüfen und Speichern -----------------------------------------------------------------------------------------------

def test_clean_policy_normalisiert_und_prueft():
    p = GP.clean_policy({"modelle": [" m1 ", "m1", ""], "domains": ["Wiki.Beispiel.DE."], "nur_lesen": None,
                         "max_freigabe_stunden": "8", "lebensdauer_tage": 30.0, "fremd": 1})
    assert p["modelle"] == ["m1"] and p["domains"] == ["wiki.beispiel.de"] and p["nur_lesen"] == []
    assert p["max_freigabe_stunden"] == 8 and p["lebensdauer_tage"] == 30 and "fremd" not in p
    for falsch in ({"max_modellaufrufe": 0}, {"lebensdauer_tage": 3651}, {"max_freigabe_stunden": 1.5},
                   {"max_modellaufrufe": True}, {"domains": ["https://x.de"]}, {"domains": ["*.*.de"]},
                   {"werkzeuggruppen": ["Web Suche"]}, {"modelle": "m1"}, {"nur_lesen": ["DAV!"]}):
        with pytest.raises(ValueError):
            GP.clean_policy(falsch)


def test_clean_prueft_einheiten_gegen_organisation():
    org = _org()
    assert set(GP.clean({"gruppen": {"a": {}, "g": {}}}, org)["gruppen"]) == {"a", "g"}
    with pytest.raises(ValueError, match="Einheit"):
        GP.clean({"gruppen": {"zz": {}}}, org)


def test_stored_beschaedigt_aktiv_sperrt_aus_bleibt_aus():
    kaputt = {"aktiv": True, "gruppen": {"a": {"max_modellaufrufe": -1}}}
    s = GP.stored(kaputt)
    assert s["aktiv"] is True and s.get("beschaedigt") is True
    w = GP.wirksam({"org": _org(), "governance": {"gruppenpolicy": kaputt}}, "tm1")
    assert w.aktiv and w.policy["modelle"] == [] and w.policy["werkzeuggruppen"] == [] and w.policy["domains"] == []
    assert GP.stored({"aktiv": False, "gruppen": {"a": {"max_modellaufrufe": -1}}}) == GP.leer_einstellungen()
    assert GP.stored("Unsinn") == GP.leer_einstellungen()


def test_speicherort_unter_governance():
    gv = load("governance")
    cfg = _cfg({"standard": {"max_modellaufrufe": 7}})
    assert gv.einstellungen(cfg, GP.PAKET)["standard"]["max_modellaufrufe"] == 7
    assert GP.einstellungen(cfg)["standard"]["max_modellaufrufe"] == 7


def test_wirksam_aendert_eingaben_nicht():
    gp = {"aktiv": True, "gruppen": {"a": {"nur_lesen": ["dav"]}}}
    projekt = {"id": "p1", "gruppenpolicy": {"nur_lesen": ["mail"]}}
    cfg = _cfg(gp)
    GP.wirksam(cfg, "tm1", projekt)
    assert cfg["governance"]["gruppenpolicy"]["gruppen"]["a"]["nur_lesen"] == ["dav"]
    assert projekt["gruppenpolicy"]["nur_lesen"] == ["mail"]
