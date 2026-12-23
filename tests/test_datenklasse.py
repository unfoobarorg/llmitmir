"""Datenklasse an Konnektor, Zugang, Projekt und Aufgabe (datenklasse.py, KI-Strategie P0.3, ADR-0024)."""
from __future__ import annotations

import ast

import pytest
from _lm import BASE, load

DK = load("datenklasse")
CN = load("connectors")
C = load("credentials")

NC = {"name": "Nextcloud", "type": "webdav", "fixed": {"url": "https://cloud.example.org"}}


class _St:
    def __init__(self, creds):
        self.meta = {"credentials": creds}


def _build(old: dict | None, **c):
    M = load("manage")
    raw = {"id": "k1", "name": "Test", "type": "bearer", "scope": "eigener",
           "fields": {"url": "https://api.example.org", "token": "x"}, **c}
    return M.build_credential(_St({"k1": old} if old else {}), raw)


# ------------------------------------------------------------------ Grundlagen

def test_klassen_und_hoechste():
    assert DK.KLASSEN == ("oeffentlich", "intern", "vertraulich")
    assert DK.hoechste(["oeffentlich", "vertraulich", "intern"]) == "vertraulich"
    assert DK.hoechste(["oeffentlich", "oeffentlich"]) == "oeffentlich"
    assert DK.hoechste([]) is None
    # leere Einträge zählen als Bestand ohne Klasse
    assert DK.hoechste(["oeffentlich", None]) == DK.OHNE_KLASSE
    assert DK.mindestens("vertraulich", DK.INTERN) and DK.mindestens("intern", DK.INTERN)
    assert not DK.mindestens("oeffentlich", DK.INTERN)


def test_ohne_klasse_steht_an_einer_stelle():
    """Die Regel für den Bestand (ADR-0023 Punkt 3) ist eine Konstante mit Verweis auf die Entscheidung."""
    assert DK.OHNE_KLASSE == DK.INTERN
    assert DK.normal(None) == DK.normal("") == DK.OHNE_KLASSE
    src = (BASE / "datenklasse.py").read_text(encoding="utf-8")
    assert "Entschieden am 23.12.2026 (ADR-0023 Punkt 3)" in src
    # Nirgends sonst ein eigener Standard für „ohne Klasse“: alle Lesefunktionen gehen über normal()
    tree = ast.parse(src)
    zuweisungen = [n.targets[0].id for n in ast.walk(tree) if isinstance(n, ast.Assign)
                   and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "OHNE_KLASSE"]
    assert zuweisungen == ["OHNE_KLASSE"]


def test_ohne_klasse_folgt_der_konstante(monkeypatch):
    """Ändert die Abstimmung die Regel, folgen Konnektor, Zugang, Projekt und Aufgabe ohne Datenumstellung."""
    monkeypatch.setattr(DK, "OHNE_KLASSE", DK.OEFFENTLICH)
    assert DK.projekt_klasse({"id": "p1"}) == "oeffentlich"
    assert DK.zugang_klasse({"id": "k1"}, {}) == "oeffentlich"
    assert DK.konnektor_klasse({"id": "kn"}) == "oeffentlich"
    assert DK.aufgabe_klasse({"project_id": None}, {}) == "oeffentlich"


def test_unbekannter_wert_gilt_als_hoechste_klasse():
    assert DK.normal("geheim") == "vertraulich"
    assert DK.normal("öffentlich") == "oeffentlich" and DK.normal("Vertraulich+") == "vertraulich"


def test_clean():
    assert DK.clean("intern") == "intern" and DK.clean("vertraulich+") == "vertraulich"
    assert DK.clean("") is None and DK.clean(None) is None
    with pytest.raises(ValueError, match="unbekannte Datenklasse"):
        DK.clean("streng geheim")
    with pytest.raises(ValueError, match="Datenklasse wählen"):
        DK.clean("", pflicht=True)


# ------------------------------------------------------------------ Konnektor

def test_konnektor_klasse_wird_gespeichert():
    k = CN.clean([dict(NC, datenklasse="vertraulich", personenbezogen=True)])[0]
    assert k["datenklasse"] == "vertraulich" and k["personenbezogen"] is True
    view = CN.public_view(k)
    assert view["datenklasse"] == "vertraulich" and view["personenbezogen"] is True


def test_konnektor_ohne_policy_keine_pflicht():
    """ADR-0023: ohne Gruppen-Policy lässt sich ein Konnektor wie bisher ohne Klasse anlegen."""
    k = CN.clean([NC])[0]
    assert k["datenklasse"] is None and k["personenbezogen"] is False
    assert CN.public_view(k)["datenklasse"] == DK.OHNE_KLASSE


def test_konnektor_pflicht_bei_neu_mit_policy():
    with pytest.raises(ValueError, match="Datenklasse wählen"):
        CN.clean([NC], [], pflicht=True)
    with pytest.raises(ValueError, match="unbekannte Datenklasse"):
        CN.clean([dict(NC, datenklasse="quatsch")])


def test_konnektor_bestand_bleibt_ohne_klasse_mit_policy():
    """Bestehende Konnektoren ohne Klasse lassen sich weiter speichern (Bestand, OHNE_KLASSE beim Lesen) …"""
    alt = CN.clean([NC])[0]
    neu = CN.clean([dict(NC, id=alt["id"])], [alt], pflicht=True)[0]
    assert neu["datenklasse"] is None
    # … eine einmal gesetzte Klasse lässt sich unter Pflicht aber nicht wieder leeren
    gesetzt = CN.clean([dict(NC, id=alt["id"], datenklasse="intern")], [alt], pflicht=True)[0]
    with pytest.raises(ValueError, match="Datenklasse wählen"):
        CN.clean([dict(NC, id=alt["id"], datenklasse="")], [gesetzt], pflicht=True)


def test_personenbezogen_bleibt_ohne_angabe():
    alt = CN.clean([dict(NC, personenbezogen=True)])[0]
    raw = {k: v for k, v in alt.items() if k != "personenbezogen"}
    assert CN.clean([raw], [alt])[0]["personenbezogen"] is True


def test_policy_schalter():
    assert DK.policy_aktiv({}) is False
    assert DK.policy_aktiv({"governance": {"gruppenpolicy": {"aktiv": True}}}) is True
    assert DK.policy_aktiv({"governance": {"gruppenpolicy": {"aktiv": "ja"}}}) is False


# ------------------------------------------------------------------ Zugang

def test_zugang_erbt_vom_konnektor():
    cfg = {"connectors": [{"id": "kn1", "datenklasse": "vertraulich", "personenbezogen": True}]}
    cred = {"id": "k1", "connector_id": "kn1", "datenklasse": "oeffentlich", "personenbezogen": False}
    assert DK.zugang_klasse(cred, cfg) == "vertraulich"       # eigene Angabe zählt nicht
    assert DK.zugang_personenbezogen(cred, cfg) is True
    assert DK.zugang_ansicht(cred, cfg) == {"datenklasse_wirksam": "vertraulich", "personenbezogen_wirksam": True,
                                            "datenklasse_geerbt": True, "datenklasse_gesetzt": True}


def test_zugang_eines_geloeschten_konnektors():
    cred = {"id": "k1", "connector_id": "weg", "datenklasse": "oeffentlich"}
    assert DK.zugang_klasse(cred, {"connectors": []}) == DK.OHNE_KLASSE


def test_eigener_zugang_waehlbar():
    cred = _build(None, datenklasse="oeffentlich", personenbezogen=True)
    assert cred["datenklasse"] == "oeffentlich" and cred["personenbezogen"] is True
    assert DK.zugang_klasse(cred, {}) == "oeffentlich"
    # ohne Angabe bleibt der bisherige Wert
    again = _build(cred, notes="x")
    assert again["datenklasse"] == "oeffentlich" and again["personenbezogen"] is True
    with pytest.raises(ValueError, match="unbekannte Datenklasse"):
        _build(None, datenklasse="streng")


def test_eigener_zugang_ohne_angabe_ist_bestand():
    cred = _build(None)
    assert cred["datenklasse"] is None
    assert DK.zugang_klasse(cred, {}) == DK.OHNE_KLASSE
    assert DK.zugang_ansicht(cred, {})["datenklasse_gesetzt"] is False


def test_konnektor_zugang_nimmt_keine_eigene_klasse():
    old = {"id": "k1", "name": "Test", "type": "bearer", "scope": "dedicated", "created": 1, "connector_id": "kn1",
           "fields": {"url": "https://api.example.org", "token": "x"}}
    cred = _build(old, datenklasse="oeffentlich", personenbezogen=True)
    assert cred["datenklasse"] is None and cred["personenbezogen"] is False


def test_kopie_uebernimmt_klasse():
    old = {"id": "k1", "name": "A", "type": "bearer", "fields": {"url": "https://a.example", "token": "geheim"},
           "datenklasse": "vertraulich", "personenbezogen": True}
    kopie = C.duplicate(old, "k2", "A (Kopie)", 1)
    assert kopie["datenklasse"] == "vertraulich" and kopie["personenbezogen"] is True


# ------------------------------------------------------------------ Projekt und Aufgabe

def test_neues_projekt_ist_intern():
    assert DK.projekt_felder({"name": "X"}, {"created": 1}) == {"datenklasse": "intern"}
    assert DK.projekt_felder({"name": "X"}, None) == {"datenklasse": "intern"}
    assert DK.projekt_felder({"datenklasse": ""}, None) == {"datenklasse": "intern"}
    assert DK.projekt_felder({"datenklasse": "oeffentlich"}, None) == {"datenklasse": "oeffentlich"}


def test_neues_projekt_unabhaengig_von_ohne_klasse(monkeypatch):
    """„intern für neue Projekte“ ist entschieden (ADR-0024), die Regel für den Bestand nicht – getrennte Konstanten."""
    monkeypatch.setattr(DK, "OHNE_KLASSE", DK.OEFFENTLICH)
    assert DK.projekt_felder({}, None) == {"datenklasse": "intern"}


def test_bestehendes_projekt():
    alt = {"id": "p1", "name": "X"}
    assert DK.projekt_felder({"name": "Y"}, alt) == {"datenklasse": None}         # Bestand bleibt ohne Angabe
    assert DK.projekt_klasse(alt) == DK.OHNE_KLASSE
    gesetzt = dict(alt, datenklasse="vertraulich")
    assert DK.projekt_felder({"name": "Y"}, gesetzt) == {"datenklasse": "vertraulich"}
    assert DK.projekt_felder({"datenklasse": "intern"}, gesetzt) == {"datenklasse": "intern"}
    with pytest.raises(ValueError, match="nicht entfernen"):
        DK.projekt_felder({"datenklasse": ""}, gesetzt)


def test_aufgabe_erbt_vom_projekt():
    projekte = {"p1": {"id": "p1", "datenklasse": "vertraulich"}, "p2": {"id": "p2"}}
    assert DK.aufgabe_klasse({"project_id": "p1"}, projekte) == "vertraulich"
    assert DK.aufgabe_klasse({"project_id": "p2"}, projekte) == DK.OHNE_KLASSE
    assert DK.aufgabe_klasse({"project_id": "weg"}, projekte) == DK.OHNE_KLASSE
    assert DK.aufgabe_klasse({}, projekte) == DK.OHNE_KLASSE


def test_uebersicht():
    meta = {"projects": {"p1": {"datenklasse": "oeffentlich"}, "p2": {}},
            "credentials": {"k1": {"connector_id": "kn1"}, "k2": {"datenklasse": "vertraulich"}, "k3": {}}}
    cfg = {"connectors": [{"id": "kn1", "datenklasse": "intern"}]}
    u = DK.uebersicht(meta, cfg)
    assert u["projekte"] == {"oeffentlich": 1, "intern": 1, "vertraulich": 0}
    assert u["zugaenge"] == {"oeffentlich": 0, "intern": 2, "vertraulich": 1}
    assert u["ohne_klasse"] == {"projekte": 1, "zugaenge": 1}


# ------------------------------------------------------------------ Anbindung

def test_anbindung_in_ws_und_http():
    """Projekt speichern und Import setzen die Klasse über datenklasse.py; admin/save gibt Pflicht und Bestand mit."""
    ws = (BASE / "ws.py").read_text(encoding="utf-8")
    assert "proj.update(DK.projekt_felder(p, old))" in ws
    assert 'CN.clean(c["connectors"], cfg.get("connectors"), pflicht=DK.policy_aktiv(cfg))' in ws
    assert ws.count("DK.zugang_ansicht(") == 2
    http = (BASE / "http.py").read_text(encoding="utf-8")
    assert "DK.projekt_felder({}, old)" in http
